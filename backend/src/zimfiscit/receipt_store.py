from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.models import Receipt
from zimfiscit.worker import FdmsAcknowledgement, ReceiptJob, SignedReceipt


class ReceiptLeaseLostError(RuntimeError):
    pass


class SqlAlchemyReceiptStore:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        lease_seconds: int = 300,
        max_backoff_seconds: int = 900,
    ) -> None:
        if lease_seconds <= 0 or max_backoff_seconds <= 0:
            raise ValueError("Lease and retry limits must be positive.")
        self._sessions = sessions
        self._lease_seconds = lease_seconds
        self._max_backoff_seconds = max_backoff_seconds

    async def claim_next(self, device_id: UUID) -> ReceiptJob | None:
        return await asyncio.to_thread(self._claim_next, device_id)

    def _claim_next(self, device_id: UUID) -> ReceiptJob | None:
        now = datetime.now(UTC)
        with self._sessions.begin() as session:
            receipt = session.scalar(
                select(Receipt)
                .where(
                    Receipt.device_id == device_id,
                    Receipt.status != "accepted",
                )
                .order_by(Receipt.receipt_global_no)
                .limit(1)
                .with_for_update()
            )
            if receipt is None or receipt.status == "failed":
                return None
            if self._is_after(receipt.lease_until, now):
                return None
            if self._is_after(receipt.next_attempt_at, now):
                return None

            token = uuid4()
            receipt.claim_token = token
            receipt.lease_until = now + timedelta(seconds=self._lease_seconds)
            signed: SignedReceipt | None = None
            if receipt.receipt_hash is not None or receipt.device_signature is not None:
                if (
                    receipt.receipt_hash is None
                    or receipt.device_signature is None
                    or receipt.signed_payload is None
                ):
                    raise ValueError("Persisted receipt signature is incomplete.")
                signed = SignedReceipt(
                    receipt_hash=receipt.receipt_hash,
                    device_signature=receipt.device_signature,
                    payload=dict(receipt.signed_payload),
                )
            job_payload = dict(receipt.request_payload)
            job_payload["device_id"] = str(receipt.device_id)
            job_payload["receipt_global_no"] = receipt.receipt_global_no
            return ReceiptJob(
                id=receipt.id,
                device_id=receipt.device_id,
                receipt_global_no=receipt.receipt_global_no,
                invoice_no=receipt.invoice_no,
                payload=job_payload,
                claim_token=token,
                signed=signed,
            )

    @staticmethod
    def _is_after(value: datetime | None, moment: datetime) -> bool:
        if value is None:
            return False
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value > moment

    async def mark_signed(self, job: ReceiptJob, signed: SignedReceipt) -> None:
        await asyncio.to_thread(self._mark_signed, job, signed)

    def _mark_signed(self, job: ReceiptJob, signed: SignedReceipt) -> None:
        with self._sessions.begin() as session:
            receipt = self._locked_receipt(session, job)
            receipt.status = "signed"
            receipt.receipt_hash = signed.receipt_hash
            receipt.device_signature = signed.device_signature
            receipt.signed_payload = dict(signed.payload)

    async def mark_submitting(self, job: ReceiptJob) -> None:
        await asyncio.to_thread(self._mark_submitting, job)

    def _mark_submitting(self, job: ReceiptJob) -> None:
        with self._sessions.begin() as session:
            receipt = self._locked_receipt(session, job)
            receipt.status = "submitting"
            receipt.submit_attempts += 1

    async def mark_accepted(
        self, job: ReceiptJob, acknowledgement: FdmsAcknowledgement
    ) -> None:
        await asyncio.to_thread(self._mark_accepted, job, acknowledgement)

    def _mark_accepted(
        self, job: ReceiptJob, acknowledgement: FdmsAcknowledgement
    ) -> None:
        with self._sessions.begin() as session:
            receipt = self._locked_receipt(session, job)
            receipt.status = "accepted"
            receipt.fdms_receipt_id = acknowledgement.receipt_id
            receipt.validation_color = acknowledgement.validation_color
            receipt.validation_errors = [
                {"code": error} for error in acknowledgement.validation_errors
            ]
            receipt.claim_token = None
            receipt.lease_until = None
            receipt.next_attempt_at = None

    async def release_for_retry(self, job: ReceiptJob, error: Exception) -> None:
        await asyncio.to_thread(self._release_for_retry, job, error)

    def _release_for_retry(self, job: ReceiptJob, error: Exception) -> None:
        with self._sessions.begin() as session:
            receipt = self._locked_receipt(session, job)
            delay = min(
                2 ** min(max(receipt.submit_attempts - 1, 0), 30),
                self._max_backoff_seconds,
            )
            receipt.status = (
                "signed"
                if receipt.receipt_hash is not None
                and receipt.device_signature is not None
                else "queued"
            )
            receipt.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay)
            receipt.last_error = {"type": type(error).__name__}
            receipt.claim_token = None
            receipt.lease_until = None

    async def mark_failed(self, job: ReceiptJob, error: Exception) -> None:
        await asyncio.to_thread(self._mark_failed, job, error)

    def _mark_failed(self, job: ReceiptJob, error: Exception) -> None:
        with self._sessions.begin() as session:
            receipt = self._locked_receipt(session, job)
            receipt.status = "failed"
            receipt.last_error = {"type": type(error).__name__}
            receipt.claim_token = None
            receipt.lease_until = None

    @staticmethod
    def _locked_receipt(session: Session, job: ReceiptJob) -> Receipt:
        if job.claim_token is None:
            raise ReceiptLeaseLostError("Receipt job has no lease token.")
        receipt = session.scalar(
            select(Receipt)
            .where(
                Receipt.id == job.id,
                Receipt.device_id == job.device_id,
                Receipt.claim_token == job.claim_token,
            )
            .with_for_update()
        )
        if receipt is None:
            raise ReceiptLeaseLostError("Receipt job lease is no longer valid.")
        return receipt

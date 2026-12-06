from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from zimfiscit.fdms import FdmsError


@dataclass(frozen=True)
class ReceiptJob:
    id: UUID
    device_id: UUID
    receipt_global_no: int
    invoice_no: str
    payload: dict[str, object]
    claim_token: UUID | None = None
    signed: SignedReceipt | None = None


@dataclass(frozen=True)
class SignedReceipt:
    receipt_hash: bytes
    device_signature: bytes
    payload: dict[str, object]


@dataclass(frozen=True)
class FdmsAcknowledgement:
    receipt_id: int
    validation_color: str
    validation_errors: tuple[str, ...] = ()


class ReceiptStore(Protocol):
    async def claim_next(self, device_id: UUID) -> ReceiptJob | None:
        """Claim only the lowest queued global number for this device atomically."""
        ...

    async def mark_signed(self, job: ReceiptJob, signed: SignedReceipt) -> None: ...

    async def mark_submitting(self, job: ReceiptJob) -> None: ...

    async def mark_accepted(
        self, job: ReceiptJob, acknowledgement: FdmsAcknowledgement
    ) -> None: ...

    async def release_for_retry(self, job: ReceiptJob, error: Exception) -> None: ...

    async def mark_failed(self, job: ReceiptJob, error: Exception) -> None: ...


class ReceiptSigner(Protocol):
    async def sign(self, job: ReceiptJob) -> SignedReceipt: ...


class FdmsGateway(Protocol):
    async def submit(self, signed: SignedReceipt) -> FdmsAcknowledgement: ...


class ReceiptWorker:
    def __init__(
        self,
        store: ReceiptStore,
        signer: ReceiptSigner,
        gateway: FdmsGateway,
    ) -> None:
        self._store = store
        self._signer = signer
        self._gateway = gateway

    async def process_next(self, device_id: UUID) -> bool:
        job = await self._store.claim_next(device_id)
        if job is None:
            return False

        if job.signed is None:
            try:
                signed = await self._signer.sign(job)
            except Exception as error:
                await self._store.mark_failed(job, error)
                raise
            await self._store.mark_signed(job, signed)
        else:
            signed = job.signed
        await self._store.mark_submitting(job)
        try:
            acknowledgement = await self._gateway.submit(signed)
        except (TimeoutError, ConnectionError) as error:
            await self._store.release_for_retry(job, error)
            raise
        except FdmsError as error:
            if error.retryable:
                await self._store.release_for_retry(job, error)
            else:
                await self._store.mark_failed(job, error)
            raise

        await self._store.mark_accepted(job, acknowledgement)
        return True

    async def run(
        self,
        device_id: UUID,
        stop: asyncio.Event,
        poll_seconds: float = 1.0,
    ) -> None:
        if poll_seconds <= 0:
            raise ValueError("poll_seconds must be positive")
        while not stop.is_set():
            processed = await self.process_next(device_id)
            if not processed:
                try:
                    await asyncio.wait_for(stop.wait(), timeout=poll_seconds)
                except TimeoutError:
                    pass

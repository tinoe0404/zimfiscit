import asyncio
from uuid import uuid4

import pytest

from zimfiscit.simulator import FdmsSimulator
from zimfiscit.worker import (
    FdmsAcknowledgement,
    ReceiptJob,
    ReceiptWorker,
    SignedReceipt,
)


class Store:
    def __init__(self, with_job: bool = True) -> None:
        self.job = (
            ReceiptJob(uuid4(), uuid4(), 1, "INV-1", {"invoice_no": "INV-1"})
            if with_job
            else None
        )
        self.events: list[str] = []
        self.released: Exception | None = None

    async def claim_next(self, device_id):
        self.events.append("claim")
        if self.job is None:
            return None
        if self.job.device_id != device_id:
            return None
        job, self.job = self.job, None
        return job

    async def mark_signed(self, job, signed) -> None:
        self.events.append("signed")

    async def mark_submitting(self, job) -> None:
        self.events.append("submitting")

    async def mark_accepted(self, job, acknowledgement) -> None:
        self.events.append("accepted")

    async def release_for_retry(self, job, error) -> None:
        self.events.append("retry")
        self.released = error

    async def mark_failed(self, job, error) -> None:
        self.events.append("failed")


class Signer:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def sign(self, job) -> SignedReceipt:
        self.events.append("sign")
        return SignedReceipt(b"hash", b"signature", job.payload)


class Gateway:
    def __init__(self, events: list[str]) -> None:
        self.events = events

    async def submit(self, signed) -> FdmsAcknowledgement:
        self.events.append("submit")
        return FdmsAcknowledgement(123, "Green")


def test_worker_signs_and_submits_in_order() -> None:
    store = Store()
    worker = ReceiptWorker(store, Signer(store.events), Gateway(store.events))

    assert asyncio.run(worker.process_next(store.job.device_id)) is True
    assert store.events == [
        "claim",
        "sign",
        "signed",
        "submitting",
        "submit",
        "accepted",
    ]


class TimeoutGateway:
    async def submit(self, signed) -> FdmsAcknowledgement:
        raise TimeoutError("test timeout")


def test_worker_releases_retryable_fdms_timeout() -> None:
    store = Store()
    worker = ReceiptWorker(store, Signer(store.events), TimeoutGateway())

    with pytest.raises(TimeoutError):
        asyncio.run(worker.process_next(store.job.device_id))

    assert store.released is not None
    assert store.events[-1] == "retry"


def test_simulator_returns_red_for_documented_scenario() -> None:
    simulator = FdmsSimulator()
    signed = SignedReceipt(
        b"hash",
        b"signature",
        {"invoice_no": "INV-RED", "device_id": "device-a", "receipt_global_no": 1},
    )
    acknowledgement = asyncio.run(simulator.submit(signed))

    assert acknowledgement.validation_color == "Red"
    assert acknowledgement.validation_errors == ("RCPT026",)
    assert asyncio.run(simulator.submit(signed)) == acknowledgement


def test_simulator_rejects_receipt_global_number_gaps() -> None:
    simulator = FdmsSimulator()
    signed = SignedReceipt(
        b"hash",
        b"signature",
        {"invoice_no": "INV-2", "device_id": "device-a", "receipt_global_no": 2},
    )

    with pytest.raises(ValueError, match="ascending"):
        asyncio.run(simulator.submit(signed))


def test_worker_run_polls_until_stopped() -> None:
    async def run_worker() -> list[str]:
        store = Store(with_job=False)
        stop = asyncio.Event()
        worker = ReceiptWorker(store, Signer(store.events), Gateway(store.events))
        task = asyncio.create_task(worker.run(uuid4(), stop, poll_seconds=0.001))
        await asyncio.sleep(0.01)
        stop.set()
        await task
        return store.events

    events = asyncio.run(run_worker())
    assert len(events) > 1
    assert set(events) == {"claim"}

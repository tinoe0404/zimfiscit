from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from zimfiscit.models import Base, Business, Device, DeviceTax, FiscalDay, Receipt
from zimfiscit.receipt_service import ReceiptSubmissionService
from zimfiscit.receipt_store import SqlAlchemyReceiptStore
from zimfiscit.validation import (
    ReceiptDraft,
    ReceiptLine,
    ReceiptPayment,
    ReceiptTax,
    ReceiptType,
)
from zimfiscit.worker import FdmsAcknowledgement, SignedReceipt


def _draft(invoice_no: str) -> ReceiptDraft:
    return ReceiptDraft(
        receipt_type=ReceiptType.FISCAL_INVOICE,
        invoice_no=invoice_no,
        currency="USD",
        total=Decimal("1.00"),
        lines=(
            ReceiptLine(
                Decimal("1.00"),
                line_type="Sale",
                name="Product",
                quantity=Decimal("1"),
                tax_id=1,
            ),
        ),
        taxes=(ReceiptTax(Decimal("1.00"), tax_id=1),),
        payments=(ReceiptPayment(Decimal("1.00"), "Cash"),),
        vat_registered=False,
    )


def _fixture() -> tuple[sessionmaker[Session], Business, Device]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        business = Business(name="Example", tin="1234567890")
        session.add(business)
        session.flush()
        device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=321,
            serial_no="SN-1",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add(device)
        session.flush()
        session.add(
            DeviceTax(
                device_id=device.id,
                tax_id=1,
                tax_name="Exempt",
                tax_percent=None,
                valid_from=date(2020, 1, 1),
            )
        )
        session.add(FiscalDay(device_id=device.id, fiscal_day_no=1, status="Opened"))
        session.flush()
        return sessions, business, device


def test_store_reuses_identical_signature_on_retry() -> None:
    async def run() -> None:
        sessions, business, device = _fixture()
        service = ReceiptSubmissionService(sessions)
        service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=_draft("INV-1"),
            receipt_date_local=datetime(2026, 12, 5, 10),
        )
        store = SqlAlchemyReceiptStore(sessions, max_backoff_seconds=1)
        job = await store.claim_next(device.id)
        assert job is not None
        signed = SignedReceipt(b"hash-1", b"signature-1", {"exact": "signed bytes"})
        await store.mark_signed(job, signed)
        await store.mark_submitting(job)
        await store.release_for_retry(job, TimeoutError("network timeout"))

        with sessions.begin() as session:
            receipt = session.query(Receipt).one()
            receipt.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)

        retried = await store.claim_next(device.id)
        assert retried is not None
        assert retried.signed == signed
        await store.mark_submitting(retried)
        await store.mark_accepted(
            retried,
            FdmsAcknowledgement(55, "Green", ()),
        )
        with sessions() as session:
            receipt = session.query(Receipt).one()
            assert receipt.status == "accepted"
            assert receipt.fdms_receipt_id == 55

    import asyncio

    asyncio.run(run())


def test_failed_earlier_receipt_blocks_later_queue_entries() -> None:
    async def run() -> None:
        sessions, business, device = _fixture()
        service = ReceiptSubmissionService(sessions)
        for invoice_no in ("INV-1", "INV-2"):
            service.submit(
                business_id=business.id,
                device_id=device.id,
                draft=_draft(invoice_no),
                receipt_date_local=datetime(2026, 12, 5, 10),
            )
        store = SqlAlchemyReceiptStore(sessions)
        first = await store.claim_next(device.id)
        assert first is not None
        await store.mark_failed(first, ValueError("permanent failure"))
        assert await store.claim_next(device.id) is None

    import asyncio

    asyncio.run(run())

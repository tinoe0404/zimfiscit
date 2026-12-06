from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.models import (
    Base,
    Business,
    Device,
    DeviceTax,
    FiscalDay,
    FiscalDayCounter,
    Receipt,
)
from zimfiscit.models import (
    ReceiptLine as ReceiptLineRecord,
)
from zimfiscit.models import (
    ReceiptPayment as ReceiptPaymentRecord,
)
from zimfiscit.models import (
    ReceiptTax as ReceiptTaxRecord,
)
from zimfiscit.receipt_service import (
    ReceiptConflictError,
    ReceiptStateError,
    ReceiptSubmissionService,
    ReceiptValidationError,
)
from zimfiscit.validation import (
    ReceiptDraft,
    ReceiptLine,
    ReceiptPayment,
    ReceiptTax,
    ReceiptType,
)


def _draft(invoice_no: str = "INV-1", total: str = "6.00") -> ReceiptDraft:
    amount = Decimal(total)
    return ReceiptDraft(
        receipt_type=ReceiptType.FISCAL_INVOICE,
        invoice_no=invoice_no,
        currency="USD",
        total=amount,
        lines=(
            ReceiptLine(
                amount,
                line_type="Sale",
                name="Product",
                quantity=Decimal("1"),
                tax_id=1,
            ),
        ),
        taxes=(ReceiptTax(amount, tax_id=1),),
        payments=(ReceiptPayment(amount, "Cash"),),
        vat_registered=False,
    )


def _credit_draft(
    invoice_no: str,
    reference: str,
    *,
    total: str = "-1.00",
    tax_id: int = 1,
    currency: str = "USD",
) -> ReceiptDraft:
    amount = Decimal(total)
    return ReceiptDraft(
        receipt_type=ReceiptType.CREDIT_NOTE,
        invoice_no=invoice_no,
        currency=currency,
        total=amount,
        lines=(
            ReceiptLine(
                amount,
                line_type="Sale",
                name="Returned product",
                quantity=Decimal("1"),
                tax_id=tax_id,
            ),
        ),
        taxes=(ReceiptTax(amount, tax_id=tax_id),),
        payments=(ReceiptPayment(amount, "Cash"),),
        vat_registered=False,
        notes="Returned item",
        credit_debit_ref=reference,
    )


def _setup() -> tuple[sessionmaker[Session], Business, Device, FiscalDay]:
    engine = create_engine("sqlite:///:memory:")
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
        fiscal_day = FiscalDay(
            device_id=device.id,
            fiscal_day_no=1,
            status="Opened",
        )
        session.add(fiscal_day)
        session.flush()
        return sessions, business, device, fiscal_day


def test_submission_reserves_numbers_and_is_idempotent() -> None:
    sessions, business, device, fiscal_day = _setup()
    service = ReceiptSubmissionService(sessions)
    issued_at = datetime(2026, 12, 5, 10, 0)

    first, created = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft(),
        receipt_date_local=issued_at,
    )
    replay, replay_created = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft(),
        receipt_date_local=issued_at,
    )

    assert created is True
    assert replay_created is False
    assert replay == first
    assert first.receipt_global_no == 1
    assert first.receipt_counter == 1
    with sessions() as session:
        persisted_device = session.get(Device, device.id)
        persisted_day = session.get(FiscalDay, fiscal_day.id)
        assert persisted_device is not None
        assert persisted_day is not None
        assert persisted_device.last_receipt_global_no == 1
        assert persisted_day.last_receipt_counter == 1
        assert len(session.scalars(select(Receipt)).all()) == 1
        line = session.scalar(select(ReceiptLineRecord))
        tax = session.scalar(select(ReceiptTaxRecord))
        payment = session.scalar(select(ReceiptPaymentRecord))
        counters = session.scalars(select(FiscalDayCounter)).all()
        assert line is not None and line.line_no == 1 and line.tax_id == 1
        assert tax is not None and tax.sales_amount_with_tax == Decimal("6.00")
        assert payment is not None and payment.money_type == "Cash"
        assert {(counter.counter_type, counter.value) for counter in counters} == {
            ("SaleByTax", Decimal("6.00")),
            ("BalanceByMoneyType", Decimal("6.00")),
        }


def test_reused_invoice_number_with_different_body_conflicts() -> None:
    sessions, business, device, _ = _setup()
    service = ReceiptSubmissionService(sessions)
    issued_at = datetime(2026, 12, 5, 10, 0)
    service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft(),
        receipt_date_local=issued_at,
    )

    with pytest.raises(ReceiptConflictError):
        service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=_draft(total="7.00"),
            receipt_date_local=issued_at,
        )


def test_receipt_without_open_day_does_not_consume_number() -> None:
    sessions, business, device, fiscal_day = _setup()
    with sessions.begin() as session:
        day = session.get(FiscalDay, fiscal_day.id)
        assert day is not None
        day.status = "Closed"

    service = ReceiptSubmissionService(sessions)
    with pytest.raises(ReceiptStateError, match="no open fiscal day"):
        service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=_draft(),
            receipt_date_local=datetime(2026, 12, 5, 10, 0),
        )

    with sessions() as session:
        persisted_device = session.get(Device, device.id)
        assert persisted_device is not None
        assert persisted_device.last_receipt_global_no == 0


def test_canonical_payload_rejects_binary_float_values() -> None:
    from zimfiscit.receipt_service import _json_value

    with pytest.raises(TypeError, match="binary floating-point"):
        _json_value({"total": 0.1})


def test_credit_note_is_limited_by_accepted_original_and_updates_counters() -> None:
    sessions, business, device, fiscal_day = _setup()
    service = ReceiptSubmissionService(sessions)
    original, _ = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft("INV-ORIGINAL"),
        receipt_date_local=datetime(2026, 12, 5, 10),
    )
    with sessions.begin() as session:
        original_record = session.get(Receipt, original.id)
        assert original_record is not None
        original_record.status = "accepted"
        original_record.fdms_receipt_id = 123

    credit = ReceiptDraft(
        receipt_type=ReceiptType.CREDIT_NOTE,
        invoice_no="CN-1",
        currency="USD",
        total=Decimal("-2.00"),
        lines=(
            ReceiptLine(
                Decimal("-2.00"),
                line_type="Sale",
                name="Returned product",
                quantity=Decimal("1"),
                tax_id=1,
            ),
        ),
        taxes=(ReceiptTax(Decimal("-2.00"), tax_id=1),),
        payments=(ReceiptPayment(Decimal("-2.00"), "Cash"),),
        vat_registered=False,
        notes="Returned item",
        credit_debit_ref=str(original.id),
    )
    submitted, created = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=credit,
        receipt_date_local=datetime(2026, 12, 5, 11),
    )

    assert created is True
    with sessions() as session:
        saved = session.get(Receipt, submitted.id)
        assert saved is not None
        assert saved.original_receipt_id == original.id
        counters = session.scalars(
            select(FiscalDayCounter).where(
                FiscalDayCounter.fiscal_day_id == fiscal_day.id
            )
        ).all()
        counter_values = {
            (counter.counter_type, counter.money_type): counter.value
            for counter in counters
        }
        assert counter_values[("CreditNoteByTax", None)] == Decimal("-2.00")
        assert counter_values[("BalanceByMoneyType", "Cash")] == Decimal("4.00")

    excessive_credit = replace(
        credit,
        invoice_no="CN-2",
        total=Decimal("-5.00"),
        lines=(
            ReceiptLine(
                Decimal("-5.00"),
                line_type="Sale",
                name="Returned products",
                quantity=Decimal("1"),
                tax_id=1,
            ),
        ),
        taxes=(ReceiptTax(Decimal("-5.00"), tax_id=1),),
        payments=(ReceiptPayment(Decimal("-5.00"), "Cash"),),
    )
    with pytest.raises(ReceiptValidationError) as raised:
        service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=excessive_credit,
            receipt_date_local=datetime(2026, 12, 5, 11, 30),
        )
    assert raised.value.issues[0].code == "CREDIT_NOTE_EXCEEDS_ORIGINAL"


def test_credit_note_requires_an_accepted_original_and_valid_reference() -> None:
    sessions, business, device, _ = _setup()
    service = ReceiptSubmissionService(sessions)
    pending, _ = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft("INV-PENDING"),
        receipt_date_local=datetime(2026, 12, 5, 10),
    )

    for invoice_no, reference in (
        ("CN-PENDING", str(pending.id)),
        ("CN-MISSING", "00000000-0000-0000-0000-000000000001"),
    ):
        with pytest.raises(ReceiptValidationError) as raised:
            service.submit(
                business_id=business.id,
                device_id=device.id,
                draft=_credit_draft(invoice_no, reference),
                receipt_date_local=datetime(2026, 12, 5, 11),
            )
        assert raised.value.issues[0].code == "ORIGINAL_RECEIPT_NOT_ACCEPTED"


def test_credit_note_checks_currency_age_and_original_tax_ids() -> None:
    sessions, business, device, _ = _setup()
    service = ReceiptSubmissionService(sessions)
    original, _ = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft("INV-ORIGINAL"),
        receipt_date_local=datetime(2025, 12, 5, 10),
    )
    with sessions.begin() as session:
        original_record = session.get(Receipt, original.id)
        assert original_record is not None
        original_record.status = "accepted"
        original_record.fdms_receipt_id = 123
        session.add(
            DeviceTax(
                device_id=device.id,
                tax_id=2,
                tax_name="Exempt",
                tax_percent=None,
                valid_from=date(2020, 1, 1),
            )
        )

    cases = (
        (
            _credit_draft("CN-CURRENCY", str(original.id), currency="EUR"),
            datetime(2026, 12, 5, 11),
            "ORIGINAL_RECEIPT_CURRENCY_MISMATCH",
        ),
        (
            _credit_draft("CN-AGE", str(original.id)),
            datetime(2026, 12, 6, 11),
            "ORIGINAL_RECEIPT_DATE_INVALID",
        ),
        (
            _credit_draft("CN-TAX", str(original.id), tax_id=2),
            datetime(2026, 12, 5, 11),
            "ORIGINAL_RECEIPT_TAX_MISMATCH",
        ),
    )
    for draft, receipt_date, expected_code in cases:
        with pytest.raises(ReceiptValidationError) as raised:
            service.submit(
                business_id=business.id,
                device_id=device.id,
                draft=draft,
                receipt_date_local=receipt_date,
            )
        assert raised.value.issues[0].code == expected_code


def test_credit_note_accepts_original_at_exact_12_month_boundary() -> None:
    sessions, business, device, _ = _setup()
    service = ReceiptSubmissionService(sessions)
    original, _ = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft("INV-ORIGINAL"),
        receipt_date_local=datetime(2025, 12, 5, 10),
    )
    with sessions.begin() as session:
        original_record = session.get(Receipt, original.id)
        assert original_record is not None
        original_record.status = "accepted"
        original_record.fdms_receipt_id = 123

    result, created = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_credit_draft("CN-BOUNDARY", str(original.id)),
        receipt_date_local=datetime(2026, 12, 5, 11),
    )
    assert created is True
    assert result.receipt_global_no == 2


def test_credit_note_cannot_reference_another_business_receipt() -> None:
    sessions, business, device, _ = _setup()
    service = ReceiptSubmissionService(sessions)
    original, _ = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft("INV-OTHER-BUSINESS"),
        receipt_date_local=datetime(2026, 12, 5, 10),
    )
    with sessions.begin() as session:
        original_record = session.get(Receipt, original.id)
        assert original_record is not None
        original_record.status = "accepted"
        original_record.fdms_receipt_id = 123
        other_business = Business(name="Other", tin="9876543210")
        session.add(other_business)
        session.flush()
        other_device = Device(
            business_id=other_business.id,
            environment="test",
            zimra_device_id=322,
            serial_no="SN-2",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add(other_device)
        session.flush()
        session.add_all(
            [
                DeviceTax(
                    device_id=other_device.id,
                    tax_id=1,
                    tax_name="Exempt",
                    tax_percent=None,
                    valid_from=date(2020, 1, 1),
                ),
                FiscalDay(
                    device_id=other_device.id,
                    fiscal_day_no=1,
                    status="Opened",
                ),
            ]
        )

    with pytest.raises(ReceiptValidationError) as raised:
        service.submit(
            business_id=other_business.id,
            device_id=other_device.id,
            draft=_credit_draft("CN-FOREIGN", str(original.id)),
            receipt_date_local=datetime(2026, 12, 5, 11),
        )
    assert raised.value.issues[0].code == "ORIGINAL_RECEIPT_NOT_ACCEPTED"


def test_omitted_taxes_are_derived_for_zero_or_exempt_tax() -> None:
    sessions, business, device, _ = _setup()
    service = ReceiptSubmissionService(sessions)
    draft = replace(
        _draft("INV-NO-TAX"),
        taxes=(),
        lines=(
            ReceiptLine(
                Decimal("6.00"),
                line_type="Sale",
                name="Product",
                quantity=Decimal("1"),
                tax_id=1,
                tax_code=None,
                tax_percent=None,
            ),
        ),
    )

    result, created = service.submit(
        business_id=business.id,
        device_id=device.id,
        draft=draft,
        receipt_date_local=datetime(2026, 12, 5, 10),
    )

    assert created is True
    with sessions() as session:
        tax = session.scalar(
            select(ReceiptTaxRecord).where(ReceiptTaxRecord.receipt_id == result.id)
        )
        receipt = session.get(Receipt, result.id)
        line = session.scalar(
            select(ReceiptLineRecord).where(ReceiptLineRecord.receipt_id == result.id)
        )
        assert receipt is not None
        assert receipt.receipt_total == Decimal("6.00")
        assert tax is not None
        assert tax.tax_id == 1
        assert tax.tax_amount == Decimal("0.00")
        assert tax.sales_amount_with_tax == Decimal("6.00")
        assert line is not None
        assert line.tax_percent is None


def test_omitted_taxes_require_explicit_summary_for_non_zero_rates() -> None:
    sessions, business, device, _ = _setup()
    with sessions.begin() as session:
        session.add(
            DeviceTax(
                device_id=device.id,
                tax_id=2,
                tax_name="VAT",
                tax_percent=Decimal("15.00"),
                valid_from=date(2020, 1, 1),
            )
        )
    service = ReceiptSubmissionService(sessions)
    draft = replace(
        _draft("INV-VAT"),
        taxes=(),
        lines=(
            ReceiptLine(
                Decimal("6.00"),
                line_type="Sale",
                name="Product",
                quantity=Decimal("1"),
                tax_id=2,
            ),
        ),
    )

    with pytest.raises(ReceiptValidationError) as raised:
        service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=draft,
            receipt_date_local=datetime(2026, 12, 5, 10),
        )

    assert raised.value.issues[0].code == "TAX_CALCULATION_REQUIRED"


def test_omitted_taxes_are_not_derived_when_prices_exclude_tax() -> None:
    sessions, business, device, _ = _setup()
    service = ReceiptSubmissionService(sessions)
    draft = replace(
        _draft("INV-EXCL"),
        taxes=(),
        prices_include_tax=False,
    )

    with pytest.raises(ReceiptValidationError) as raised:
        service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=draft,
            receipt_date_local=datetime(2026, 12, 5, 10),
        )

    assert raised.value.issues[0].code == "TAX_CALCULATION_REQUIRED"

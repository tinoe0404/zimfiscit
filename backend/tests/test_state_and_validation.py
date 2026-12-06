from decimal import Decimal

import pytest

from zimfiscit.state import FiscalDayStatus, transition_day
from zimfiscit.validation import (
    Buyer,
    ReceiptDraft,
    ReceiptLine,
    ReceiptPayment,
    ReceiptTax,
    ReceiptType,
    validate_receipt,
)


def _line(
    total: Decimal,
    hs_code: str | None = None,
    tax_percent: Decimal | None = None,
) -> ReceiptLine:
    return ReceiptLine(
        total,
        hs_code,
        tax_percent,
        line_type="Sale",
        name="Product",
        quantity=Decimal("1"),
        tax_id=1,
    )


def _tax(
    sales_amount: Decimal,
    tax_amount: Decimal = Decimal("0.00"),
    tax_percent: Decimal | None = None,
) -> ReceiptTax:
    return ReceiptTax(
        sales_amount,
        tax_amount,
        tax_id=1,
        tax_percent=tax_percent,
    )


def test_fiscal_day_close_and_retry_transitions() -> None:
    status = transition_day(FiscalDayStatus.CLOSED, FiscalDayStatus.OPENED)
    status = transition_day(status, FiscalDayStatus.CLOSE_INITIATED)
    status = transition_day(status, FiscalDayStatus.CLOSE_FAILED)
    status = transition_day(status, FiscalDayStatus.CLOSE_INITIATED)
    assert transition_day(status, FiscalDayStatus.CLOSED) == FiscalDayStatus.CLOSED


def test_invalid_fiscal_day_transition_is_rejected() -> None:
    with pytest.raises(ValueError):
        transition_day(FiscalDayStatus.CLOSED, FiscalDayStatus.CLOSE_INITIATED)


def test_receipt_validation_accepts_balanced_invoice() -> None:
    receipt = ReceiptDraft(
        receipt_type=ReceiptType.FISCAL_INVOICE,
        invoice_no="INV-1",
        currency="USD",
        total=Decimal("6.00"),
        lines=(_line(Decimal("6.00"), "30049099", Decimal("15.5")),),
        taxes=(_tax(Decimal("6.00"), tax_percent=Decimal("15.5")),),
        payments=(ReceiptPayment(Decimal("6.00"), "Cash"),),
        vat_registered=True,
        buyer=Buyer("Example Ltd", "1234567890"),
    )

    assert validate_receipt(receipt) == ()


def test_receipt_validation_reports_buyer_and_total_errors() -> None:
    receipt = ReceiptDraft(
        receipt_type=ReceiptType.FISCAL_INVOICE,
        invoice_no="INV-1",
        currency="USD",
        total=Decimal("6.00"),
        lines=(_line(Decimal("6.00"), "300", Decimal("15.5")),),
        taxes=(_tax(Decimal("5.00"), tax_percent=Decimal("15.5")),),
        payments=(ReceiptPayment(Decimal("6.00"), "Cash"),),
        vat_registered=True,
        buyer=Buyer("Example Ltd", None),
    )

    codes = {issue.code for issue in validate_receipt(receipt)}
    assert codes == {
        "INVALID_HS_CODE",
        "TAX_TOTAL_MISMATCH",
        "TAX_LINE_TOTAL_MISMATCH",
        "BUYER_FIELDS_REQUIRED_TOGETHER",
    }


def test_credit_note_requires_reference_and_notes() -> None:
    receipt = ReceiptDraft(
        receipt_type=ReceiptType.CREDIT_NOTE,
        invoice_no="CN-1",
        currency="USD",
        total=Decimal("-1.00"),
        lines=(_line(Decimal("-1.00")),),
        taxes=(_tax(Decimal("-1.00")),),
        payments=(ReceiptPayment(Decimal("-1.00"), "Cash"),),
        vat_registered=False,
    )

    assert "CREDIT_DEBIT_REFERENCE_REQUIRED" in {
        issue.code for issue in validate_receipt(receipt)
    }


def test_non_vat_business_cannot_charge_vat() -> None:
    receipt = ReceiptDraft(
        receipt_type=ReceiptType.FISCAL_INVOICE,
        invoice_no="INV-2",
        currency="USD",
        total=Decimal("6.00"),
        lines=(_line(Decimal("6.00"), tax_percent=Decimal("15.5")),),
        taxes=(_tax(Decimal("6.00"), Decimal("0.81"), Decimal("15.5")),),
        payments=(ReceiptPayment(Decimal("6.00"), "Cash"),),
        vat_registered=False,
    )

    assert "VAT_NOT_ALLOWED" in {issue.code for issue in validate_receipt(receipt)}


def test_buyer_object_requires_both_name_and_tin() -> None:
    receipt = ReceiptDraft(
        receipt_type=ReceiptType.FISCAL_INVOICE,
        invoice_no="INV-3",
        currency="USD",
        total=Decimal("6.00"),
        lines=(_line(Decimal("6.00")),),
        taxes=(_tax(Decimal("6.00")),),
        payments=(ReceiptPayment(Decimal("6.00"), "Cash"),),
        vat_registered=False,
        buyer=Buyer(None, None),
    )

    assert "BUYER_FIELDS_REQUIRED_TOGETHER" in {
        issue.code for issue in validate_receipt(receipt)
    }

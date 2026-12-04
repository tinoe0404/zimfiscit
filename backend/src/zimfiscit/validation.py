from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum


class ReceiptType(StrEnum):
    FISCAL_INVOICE = "FiscalInvoice"
    CREDIT_NOTE = "CreditNote"
    DEBIT_NOTE = "DebitNote"


@dataclass(frozen=True)
class ReceiptLine:
    total: Decimal
    hs_code: str | None = None
    tax_percent: Decimal | None = None


@dataclass(frozen=True)
class ReceiptTax:
    sales_amount_with_tax: Decimal
    tax_amount: Decimal = Decimal("0.00")


@dataclass(frozen=True)
class ReceiptPayment:
    amount: Decimal


@dataclass(frozen=True)
class Buyer:
    register_name: str | None
    tin: str | None


@dataclass(frozen=True)
class ReceiptDraft:
    receipt_type: ReceiptType
    invoice_no: str
    currency: str
    total: Decimal
    lines: tuple[ReceiptLine, ...]
    taxes: tuple[ReceiptTax, ...]
    payments: tuple[ReceiptPayment, ...]
    vat_registered: bool
    prices_include_tax: bool = True
    buyer: Buyer | None = None
    notes: str | None = None
    credit_debit_ref: str | None = None


@dataclass(frozen=True)
class ValidationIssue:
    code: str
    field: str
    detail: str


def _valid_amount(value: Decimal) -> bool:
    if not isinstance(value, Decimal) or not value.is_finite():
        return False
    try:
        return value == value.quantize(Decimal("0.01"))
    except InvalidOperation:
        return False


def _valid_percent(value: Decimal | None) -> bool:
    if value is None:
        return True
    if not isinstance(value, Decimal) or not value.is_finite():
        return False
    try:
        return value == value.quantize(Decimal("0.01"))
    except InvalidOperation:
        return False


def validate_receipt(receipt: ReceiptDraft) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []
    if not isinstance(receipt.receipt_type, ReceiptType):
        issues.append(
            ValidationIssue(
                "INVALID_RECEIPT_TYPE", "receipt_type", "Unsupported receipt type."
            )
        )
    if not receipt.invoice_no or len(receipt.invoice_no) > 50:
        issues.append(
            ValidationIssue(
                "INVALID_INVOICE_NO",
                "invoice_no",
                "Invoice number is required and limited to 50 characters.",
            )
        )
    if not re.fullmatch(r"[A-Z]{3}", receipt.currency):
        issues.append(
            ValidationIssue(
                "INVALID_CURRENCY",
                "currency",
                "Currency must be a three-letter uppercase ISO code.",
            )
        )
    if not receipt.lines:
        issues.append(
            ValidationIssue(
                "LINES_REQUIRED", "lines", "At least one receipt line is required."
            )
        )
    if not receipt.taxes:
        issues.append(
            ValidationIssue(
                "TAXES_REQUIRED",
                "taxes",
                "At least one tax summary line is required.",
            )
        )
    if not receipt.payments:
        issues.append(
            ValidationIssue(
                "PAYMENTS_REQUIRED",
                "payments",
                "At least one payment line is required.",
            )
        )

    monetary_values = [receipt.total]
    monetary_values.extend(line.total for line in receipt.lines)
    monetary_values.extend(tax.sales_amount_with_tax for tax in receipt.taxes)
    monetary_values.extend(tax.tax_amount for tax in receipt.taxes)
    monetary_values.extend(payment.amount for payment in receipt.payments)
    if any(not _valid_amount(value) for value in monetary_values):
        issues.append(
            ValidationIssue(
                "INVALID_AMOUNT_PRECISION",
                "amounts",
                "Amounts must be Decimal values with at most two fractional digits.",
            )
        )
        return tuple(issues)
    if any(not _valid_percent(line.tax_percent) for line in receipt.lines):
        issues.append(
            ValidationIssue(
                "INVALID_TAX_PERCENT",
                "lines",
                "Tax percentages must be Decimal values with at most two "
                "fractional digits.",
            )
        )
        return tuple(issues)

    tax_sales_total = sum(
        (tax.sales_amount_with_tax for tax in receipt.taxes), Decimal("0.00")
    )
    payment_total = sum(
        (payment.amount for payment in receipt.payments), Decimal("0.00")
    )
    if tax_sales_total != receipt.total:
        issues.append(
            ValidationIssue(
                "TAX_TOTAL_MISMATCH",
                "taxes",
                "Tax sales amounts must equal the receipt total.",
            )
        )
    if payment_total != receipt.total:
        issues.append(
            ValidationIssue(
                "PAYMENT_TOTAL_MISMATCH",
                "payments",
                "Payment amounts must equal the receipt total.",
            )
        )

    if receipt.buyer and (
        not receipt.buyer.register_name
        or not receipt.buyer.register_name.strip()
        or not receipt.buyer.tin
        or not receipt.buyer.tin.strip()
    ):
        issues.append(
            ValidationIssue(
                "BUYER_FIELDS_REQUIRED_TOGETHER",
                "buyer",
                "Buyer register_name and TIN must be provided together.",
            )
        )

    line_total = sum((line.total for line in receipt.lines), Decimal("0.00"))
    expected_total = line_total
    if not receipt.prices_include_tax:
        expected_total += sum(
            (tax.tax_amount for tax in receipt.taxes), Decimal("0.00")
        )
    if expected_total != receipt.total:
        issues.append(
            ValidationIssue(
                "LINE_TOTAL_MISMATCH",
                "lines",
                "Line totals and tax do not equal the receipt total.",
            )
        )

    if receipt.vat_registered:
        for index, line in enumerate(receipt.lines):
            expected_length = 8 if line.tax_percent in (None, Decimal("0")) else None
            valid_lengths = {expected_length} if expected_length else {4, 8}
            if (
                not line.hs_code
                or not re.fullmatch(r"[0-9]+", line.hs_code)
                or len(line.hs_code) not in valid_lengths
            ):
                issues.append(
                    ValidationIssue(
                        "INVALID_HS_CODE",
                        f"lines[{index}].hs_code",
                        "VAT-registered receipts require an HS code of the "
                        "allowed length.",
                    )
                )
    elif any(
        line.tax_percent is not None and line.tax_percent > 0 for line in receipt.lines
    ):
        issues.append(
            ValidationIssue(
                "VAT_NOT_ALLOWED",
                "lines",
                "VAT cannot be charged when the taxpayer is not VAT registered.",
            )
        )

    if receipt.receipt_type in (ReceiptType.CREDIT_NOTE, ReceiptType.DEBIT_NOTE):
        if not receipt.notes or not receipt.credit_debit_ref:
            issues.append(
                ValidationIssue(
                    "CREDIT_DEBIT_REFERENCE_REQUIRED",
                    "credit_debit_ref",
                    "Credit and debit notes require notes and an original "
                    "receipt reference.",
                )
            )

    return tuple(issues)

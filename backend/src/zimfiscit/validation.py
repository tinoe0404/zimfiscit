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
    line_type: str | None = None
    name: str | None = None
    price: Decimal | None = None
    quantity: Decimal | None = None
    tax_id: int | None = None
    tax_code: str | None = None


@dataclass(frozen=True)
class ReceiptTax:
    sales_amount_with_tax: Decimal
    tax_amount: Decimal = Decimal("0.00")
    tax_id: int | None = None
    tax_code: str | None = None
    tax_percent: Decimal | None = None


@dataclass(frozen=True)
class ReceiptPayment:
    amount: Decimal
    money_type: str | None = None


@dataclass(frozen=True)
class Buyer:
    register_name: str | None
    tin: str | None
    trade_name: str | None = None
    vat_number: str | None = None
    address: dict[str, object] | None = None
    contacts: dict[str, object] | None = None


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
    print_form: str = "Receipt48"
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


def _valid_six_decimal_value(value: Decimal | None) -> bool:
    if value is None:
        return True
    if not isinstance(value, Decimal) or not value.is_finite():
        return False
    try:
        return value == value.quantize(Decimal("0.000001"))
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
    if receipt.print_form not in {"Receipt48", "InvoiceA4"}:
        issues.append(
            ValidationIssue(
                "INVALID_PRINT_FORM",
                "print_form",
                "Print form must be Receipt48 or InvoiceA4.",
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

    for index, line in enumerate(receipt.lines):
        if line.line_type not in {"Sale", "Discount"}:
            issues.append(
                ValidationIssue(
                    "INVALID_LINE_TYPE",
                    f"lines[{index}].line_type",
                    "Line type must be Sale or Discount.",
                )
            )
        if not line.name or not line.name.strip() or len(line.name) > 200:
            issues.append(
                ValidationIssue(
                    "INVALID_LINE_NAME",
                    f"lines[{index}].name",
                    "Line name is required and limited to 200 characters.",
                )
            )
        if line.tax_id is None or line.tax_id < 0:
            issues.append(
                ValidationIssue(
                    "INVALID_TAX_ID",
                    f"lines[{index}].tax_id",
                    "A non-negative tax ID is required for every line.",
                )
            )
        if line.quantity is None or not line.quantity.is_finite() or line.quantity <= 0:
            issues.append(
                ValidationIssue(
                    "INVALID_QUANTITY",
                    f"lines[{index}].quantity",
                    "Line quantity must be greater than zero.",
                )
            )
        if line.tax_code is not None and not 1 <= len(line.tax_code) <= 3:
            issues.append(
                ValidationIssue(
                    "INVALID_TAX_CODE",
                    f"lines[{index}].tax_code",
                    "Tax code is limited to three characters.",
                )
            )
    line_tax_codes = [line.tax_code is not None for line in receipt.lines]
    if line_tax_codes and any(line_tax_codes) and not all(line_tax_codes):
        issues.append(
            ValidationIssue(
                "INCONSISTENT_TAX_CODES",
                "lines",
                "Tax codes must be provided for every line or for none.",
            )
        )

    for index, tax in enumerate(receipt.taxes):
        if tax.tax_id is None or tax.tax_id < 0:
            issues.append(
                ValidationIssue(
                    "INVALID_TAX_ID",
                    f"taxes[{index}].tax_id",
                    "A non-negative tax ID is required for every tax summary.",
                )
            )
        if tax.tax_code is not None and not 1 <= len(tax.tax_code) <= 3:
            issues.append(
                ValidationIssue(
                    "INVALID_TAX_CODE",
                    f"taxes[{index}].tax_code",
                    "Tax code is limited to three characters.",
                )
            )
    for index, payment in enumerate(receipt.payments):
        if payment.money_type not in {
            "Cash",
            "Card",
            "MobileWallet",
            "Coupon",
            "Credit",
            "BankTransfer",
            "Other",
        }:
            issues.append(
                ValidationIssue(
                    "INVALID_MONEY_TYPE",
                    f"payments[{index}].money_type",
                    "Unsupported payment type.",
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
    if any(
        not _valid_six_decimal_value(value)
        for line in receipt.lines
        for value in (line.price, line.quantity)
    ):
        issues.append(
            ValidationIssue(
                "INVALID_LINE_PRECISION",
                "lines",
                "Line prices and quantities allow at most six fractional digits.",
            )
        )
    for index, line in enumerate(receipt.lines):
        if (
            line.price is None
            or not isinstance(line.price, Decimal)
            or not line.price.is_finite()
        ):
            continue
        if (
            (
                receipt.receipt_type is ReceiptType.CREDIT_NOTE
                and line.line_type == "Sale"
                and line.price >= 0
            )
            or (
                receipt.receipt_type is ReceiptType.FISCAL_INVOICE
                and line.line_type == "Discount"
                and line.price >= 0
            )
            or (
                receipt.receipt_type
                in {ReceiptType.FISCAL_INVOICE, ReceiptType.DEBIT_NOTE}
                and line.line_type == "Sale"
                and line.price <= 0
            )
        ):
            issues.append(
                ValidationIssue(
                    "INVALID_LINE_PRICE_SIGN",
                    f"lines[{index}].price",
                    "Line price sign does not match receipt and line type.",
                )
            )
    if any(
        not _valid_percent(value)
        for value in [
            *(line.tax_percent for line in receipt.lines),
            *(tax.tax_percent for tax in receipt.taxes),
        ]
    ):
        issues.append(
            ValidationIssue(
                "INVALID_TAX_PERCENT",
                "taxes",
                "Tax percentages must be Decimal values with at most two "
                "fractional digits.",
            )
        )
        return tuple(issues)

    if receipt.receipt_type is ReceiptType.CREDIT_NOTE:
        if any(value > 0 for value in monetary_values):
            issues.append(
                ValidationIssue(
                    "INVALID_CREDIT_NOTE_AMOUNT",
                    "amounts",
                    "Credit note amounts must be less than or equal to zero.",
                )
            )
    elif any(value < 0 for value in monetary_values):
        issues.append(
            ValidationIssue(
                "INVALID_RECEIPT_AMOUNT",
                "amounts",
                "Fiscal invoice and debit note amounts must be greater than or "
                "equal to zero.",
            )
        )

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
    if receipt.prices_include_tax:
        for index, tax in enumerate(receipt.taxes):
            matching_lines = [
                line
                for line in receipt.lines
                if line.tax_id == tax.tax_id
                and line.tax_code == tax.tax_code
                and line.tax_percent == tax.tax_percent
            ]
            line_sales_total = sum(
                (line.total for line in matching_lines), Decimal("0.00")
            )
            if not matching_lines or line_sales_total != tax.sales_amount_with_tax:
                issues.append(
                    ValidationIssue(
                        "TAX_LINE_TOTAL_MISMATCH",
                        f"taxes[{index}]",
                        "Each tax summary must match lines with the same tax ID, "
                        "tax code, and tax percentage.",
                    )
                )
        for index, line in enumerate(receipt.lines):
            has_tax_summary = any(
                line.tax_id == tax.tax_id
                and line.tax_code == tax.tax_code
                and line.tax_percent == tax.tax_percent
                for tax in receipt.taxes
            )
            if not has_tax_summary:
                issues.append(
                    ValidationIssue(
                        "TAX_SUMMARY_MISSING",
                        f"lines[{index}]",
                        "Each receipt line must be represented by a tax summary.",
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
    if receipt.receipt_type is ReceiptType.CREDIT_NOTE and receipt.total > 0:
        issues.append(
            ValidationIssue(
                "INVALID_CREDIT_NOTE_TOTAL",
                "total",
                "Credit note total must be less than or equal to zero.",
            )
        )
    if (
        receipt.receipt_type
        in (
            ReceiptType.FISCAL_INVOICE,
            ReceiptType.DEBIT_NOTE,
        )
        and receipt.total < 0
    ):
        issues.append(
            ValidationIssue(
                "INVALID_RECEIPT_TOTAL",
                "total",
                "Fiscal invoice and debit note totals must be greater than or "
                "equal to zero.",
            )
        )

    return tuple(issues)

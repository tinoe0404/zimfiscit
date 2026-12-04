from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

_CENT = Decimal("0.01")
_HEX_RE = re.compile(r"^[0-9A-Fa-f]{1,16}$")


@dataclass(frozen=True)
class ReceiptTax:
    tax_id: int
    tax_code: str
    tax_percent: Decimal | None
    tax_amount: Decimal
    sales_amount_with_tax: Decimal


@dataclass(frozen=True)
class ReceiptSigningFields:
    device_id: int
    receipt_type: str
    currency: str
    receipt_global_no: int
    receipt_date_local: str
    receipt_total: Decimal
    taxes: tuple[ReceiptTax, ...]
    previous_receipt_hash: str | None = None


def _cents(amount: Decimal) -> str:
    if not isinstance(amount, Decimal):
        raise TypeError("Amounts must be Decimal values")
    if not amount.is_finite():
        raise ValueError("Amounts must be finite")
    try:
        quantized = amount.quantize(_CENT)
    except InvalidOperation as error:
        raise ValueError("Amount cannot be represented in cents") from error
    if quantized != amount:
        raise ValueError("Amounts must have no more than two decimal places")
    return str(int(quantized * 100))


def _percent(value: Decimal | None) -> str:
    if value is None:
        return ""
    if not isinstance(value, Decimal):
        raise TypeError("Tax percentages must be Decimal values")
    if not value.is_finite():
        raise ValueError("Tax percentages must be finite")
    try:
        quantized = value.quantize(_CENT)
    except InvalidOperation as error:
        raise ValueError(
            "Tax percentage cannot be represented with two decimals"
        ) from error
    if quantized != value:
        raise ValueError("Tax percentages must have no more than two decimal places")
    return f"{quantized:.2f}"


def receipt_signing_string(fields: ReceiptSigningFields) -> str:
    """Build the receipt hash/signature input string from ZIMRA section 13.2.1."""
    tax_parts: list[str] = []
    ordered_taxes = sorted(
        fields.taxes, key=lambda tax: (tax.tax_id, tax.tax_code.upper())
    )
    for tax in ordered_taxes:
        tax_parts.extend(
            (
                tax.tax_code.upper(),
                _percent(tax.tax_percent),
                _cents(tax.tax_amount),
                _cents(tax.sales_amount_with_tax),
            )
        )

    parts = (
        str(fields.device_id),
        fields.receipt_type.upper(),
        fields.currency.upper(),
        str(fields.receipt_global_no),
        fields.receipt_date_local,
        _cents(fields.receipt_total),
        "".join(tax_parts),
        fields.previous_receipt_hash or "",
    )
    return "".join(parts)


def sha256_base64(value: str) -> str:
    return base64.b64encode(hashlib.sha256(value.encode("utf-8")).digest()).decode(
        "ascii"
    )


def verification_code(receipt_qr_data: str) -> str:
    if not _HEX_RE.fullmatch(receipt_qr_data):
        raise ValueError("receipt_qr_data must contain 1 to 16 hexadecimal characters")
    padded = receipt_qr_data.upper().zfill(16)
    return "-".join(padded[index : index + 4] for index in range(0, 16, 4))


def qr_code_url(
    qr_url: str,
    device_id: int,
    receipt_date: date,
    receipt_global_no: int,
    receipt_qr_data: str,
) -> str:
    if not qr_url:
        raise ValueError("qr_url is required")
    if not 0 <= device_id <= 9_999_999_999:
        raise ValueError("device_id must fit in 10 digits")
    if not 0 <= receipt_global_no <= 9_999_999_999:
        raise ValueError("receipt_global_no must fit in 10 digits")
    if not _HEX_RE.fullmatch(receipt_qr_data):
        raise ValueError("receipt_qr_data must contain 1 to 16 hexadecimal characters")

    prefix = qr_url if qr_url.endswith("/") else f"{qr_url}/"
    return (
        f"{prefix}{device_id:010d}{receipt_date:%d%m%Y}"
        f"{receipt_global_no:010d}{receipt_qr_data.upper().zfill(16)}"
    )

from datetime import date
from decimal import Decimal

import pytest

from zimfiscit.protocol import (
    ReceiptSigningFields,
    ReceiptTax,
    qr_code_url,
    receipt_signing_string,
    sha256_base64,
    verification_code,
)


def test_receipt_invoice_example_matches_zimra_concatenation() -> None:
    fields = ReceiptSigningFields(
        device_id=321,
        receipt_type="FiscalInvoice",
        currency="ZWL",
        receipt_global_no=432,
        receipt_date_local="2019-09-19T15:43:12",
        receipt_total=Decimal("9450.00"),
        taxes=(
            ReceiptTax(1, "A", None, Decimal("0.00"), Decimal("2500.00")),
            ReceiptTax(2, "B", Decimal("0"), Decimal("0.00"), Decimal("3500.00")),
            ReceiptTax(3, "C", Decimal("15"), Decimal("150.00"), Decimal("1150.00")),
            ReceiptTax(3, "D", Decimal("15"), Decimal("300.00"), Decimal("2300.00")),
        ),
        previous_receipt_hash="hNVJXP/ACOiE8McD3pKsDlqBXpuaUqQOfPnMyfZWI9k=",
    )

    signing_string = receipt_signing_string(fields)
    assert signing_string == (
        "321FISCALINVOICEZWL4322019-09-19T15:43:12945000"
        "A0250000B0.000350000C15.0015000115000D15.0030000230000"
        "hNVJXP/ACOiE8McD3pKsDlqBXpuaUqQOfPnMyfZWI9k="
    )


def test_fiscal_day_hash_example_matches_zimra_hash_for_published_string() -> None:
    signing_string = (
        "321842019-09-23"
        "SALEBYTAXZWL2300000SALEBYTAXZWL0.001200000"
        "SALEBYTAXUSD14.502500SALEBYTAXZWL15.001200"
        "SALETAXBYTAXUSD15.00250SALETAXBYTAXZWL15.00230000"
        "BALANCEBYMONEYTYPEUSDLCASH3700"
        "BALANCEBYMONEYTYPEZWLCASH2000000"
        "BALANCEBYMONEYTYPEZWLCARD1500000"
    )
    assert (
        sha256_base64(signing_string) == "OdT8lLI0JXhXl1XQgr64Zb1ltFDksFXThVxqM6O8xZE="
    )


@pytest.mark.parametrize(
    ("device_id", "receipt_date", "global_no", "qr_data", "expected"),
    [
        (
            321,
            date(2023, 4, 3),
            1_112_223_331,
            "4C8BE27663330417",
            "https://invoice.zimra.co.zw/00000003210304202311122233314C8BE27663330417",
        ),
        (
            322,
            date(2023, 4, 4),
            1_332,
            "C10B0476B3B14678",
            "https://invoice.zimra.co.zw/0000000322040420230000001332C10B0476B3B14678",
        ),
    ],
)
def test_qr_code_url_matches_zimra_examples(
    device_id: int,
    receipt_date: date,
    global_no: int,
    qr_data: str,
    expected: str,
) -> None:
    assert (
        qr_code_url(
            "https://invoice.zimra.co.zw",
            device_id,
            receipt_date,
            global_no,
            qr_data,
        )
        == expected
    )


def test_verification_code_matches_zimra_print_example() -> None:
    assert verification_code("4C8BE27663330417") == "4C8B-E276-6333-0417"


def test_invalid_qr_data_is_rejected() -> None:
    with pytest.raises(ValueError):
        verification_code("not-hex")

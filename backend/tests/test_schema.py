import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zimfiscit.models import Base, Business


def test_schema_creates_on_sqlite_for_local_tests() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    assert set(Base.metadata.tables) == {
        "businesses",
        "devices",
        "fiscal_days",
        "fiscal_day_counters",
        "receipts",
        "receipt_lines",
        "receipt_taxes",
        "receipt_payments",
    }

    assert "vendor_id" not in Base.metadata.tables["businesses"].columns


def test_business_taxpayer_is_unique_across_accounts() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        session.add_all(
            [
                Business(name="First account", tin="1234567890"),
                Business(name="Second account", tin="1234567890"),
            ]
        )
        with pytest.raises(IntegrityError):
            session.flush()

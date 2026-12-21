import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from zimfiscit.models import Account, Base, Business


def test_schema_creates_on_sqlite_for_local_tests() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    assert set(Base.metadata.tables) == {
        "accounts",
        "api_keys",
        "alert_contacts",
        "alerts",
        "audit_log",
        "businesses",
        "compliance_obligations",
        "device_keys",
        "device_taxes",
        "devices",
        "fiscal_days",
        "fiscal_day_counters",
        "receipts",
        "receipt_lines",
        "receipt_taxes",
        "receipt_payments",
        "tax_clearance_certificates",
        "webhook_deliveries",
        "webhook_endpoints",
        "zimra_calls",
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


def test_email_maps_to_one_business() -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        business = Business(name="One account", tin="1234567890")
        session.add(business)
        session.flush()
        session.add_all(
            [
                Account(
                    email="owner@example.com",
                    business_id=business.id,
                ),
                Account(
                    email="owner@example.com",
                    business_id=business.id,
                ),
            ]
        )
        with pytest.raises(IntegrityError):
            session.flush()


def test_alembic_upgrade_and_downgrade_create_schema(tmp_path) -> None:
    database = tmp_path / "migration.db"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database}")

    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    assert "businesses" in inspect(engine).get_table_names()
    application_tables = set(inspect(engine).get_table_names()) - {"alembic_version"}
    assert application_tables == set(Base.metadata.tables)
    receipt_columns = {
        column["name"] for column in inspect(engine).get_columns("receipts")
    }
    assert "original_receipt_id" in receipt_columns

    command.downgrade(config, "base")

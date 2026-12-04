from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import Uuid


class Base(DeclarativeBase):
    pass


class Business(Base):
    __tablename__ = "businesses"
    __table_args__ = (UniqueConstraint("tin", name="uq_businesses_tin"),)

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    tin: Mapped[str] = mapped_column(String(10), nullable=False)
    vat_number: Mapped[str | None] = mapped_column(String(9))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        UniqueConstraint("environment", "zimra_device_id"),
        CheckConstraint(
            "environment IN ('test', 'production')", name="ck_device_environment"
        ),
        CheckConstraint(
            "status IN ('pending', 'active', 'blocked', 'error')",
            name="ck_device_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    environment: Mapped[str] = mapped_column(String(16), nullable=False)
    zimra_device_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    serial_no: Mapped[str] = mapped_column(String(20), nullable=False)
    model_name: Mapped[str] = mapped_column(String(100), nullable=False)
    model_version: Mapped[str] = mapped_column(String(50), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    last_receipt_global_no: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0
    )


class FiscalDay(Base):
    __tablename__ = "fiscal_days"
    __table_args__ = (
        UniqueConstraint("device_id", "fiscal_day_no"),
        CheckConstraint(
            "status IN ('Closed', 'Opened', 'CloseInitiated', 'CloseFailed')",
            name="ck_fiscal_day_status",
        ),
        Index(
            "uq_fiscal_days_one_nonclosed_per_device",
            "device_id",
            unique=True,
            postgresql_where=text("status <> 'Closed'"),
            sqlite_where=text("status <> 'Closed'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    device_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fiscal_day_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="Closed")
    opened_at_local: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    closed_at_local: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))


class FiscalDayCounter(Base):
    __tablename__ = "fiscal_day_counters"
    __table_args__ = (
        UniqueConstraint(
            "fiscal_day_id",
            "counter_type",
            "currency",
            "tax_id",
            "money_type",
            postgresql_nulls_not_distinct=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    fiscal_day_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fiscal_days.id", ondelete="RESTRICT"),
        nullable=False,
    )
    counter_type: Mapped[str] = mapped_column(String(40), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    tax_id: Mapped[int | None] = mapped_column(Integer)
    tax_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    money_type: Mapped[str | None] = mapped_column(String(20))
    value: Mapped[Decimal] = mapped_column(Numeric(19, 2), nullable=False)


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (
        UniqueConstraint("device_id", "receipt_global_no"),
        UniqueConstraint("device_id", "fiscal_day_id", "receipt_counter"),
        UniqueConstraint("business_id", "invoice_no"),
        CheckConstraint(
            "status IN ('queued', 'signed', 'submitting', 'accepted', 'failed')",
            name="ck_receipt_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    device_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="RESTRICT"),
        nullable=False,
    )
    fiscal_day_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("fiscal_days.id", ondelete="RESTRICT"),
        nullable=False,
    )
    receipt_global_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    receipt_counter: Mapped[int] = mapped_column(Integer, nullable=False)
    invoice_no: Mapped[str] = mapped_column(String(50), nullable=False)
    receipt_type: Mapped[str] = mapped_column(String(20), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    receipt_total: Mapped[Decimal] = mapped_column(Numeric(21, 2), nullable=False)
    request_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    request_payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    signing_string: Mapped[str | None] = mapped_column(Text)
    receipt_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    device_signature: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    fdms_receipt_id: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class ReceiptLine(Base):
    __tablename__ = "receipt_lines"
    __table_args__ = (UniqueConstraint("receipt_id", "line_no"),)

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    receipt_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("receipts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    line_no: Mapped[int] = mapped_column(Integer, nullable=False)
    line_type: Mapped[str] = mapped_column(String(16), nullable=False)
    hs_code: Mapped[str | None] = mapped_column(String(8))
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    price: Mapped[Decimal | None] = mapped_column(Numeric(25, 6))
    quantity: Mapped[Decimal] = mapped_column(Numeric(25, 6), nullable=False)
    line_total: Mapped[Decimal] = mapped_column(Numeric(21, 2), nullable=False)
    tax_code: Mapped[str | None] = mapped_column(String(1))
    tax_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    tax_id: Mapped[int] = mapped_column(Integer, nullable=False)


class ReceiptTax(Base):
    __tablename__ = "receipt_taxes"
    __table_args__ = (UniqueConstraint("receipt_id", "tax_id", "tax_code"),)

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    receipt_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("receipts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    tax_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_code: Mapped[str | None] = mapped_column(String(1))
    tax_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(21, 2), nullable=False)
    sales_amount_with_tax: Mapped[Decimal] = mapped_column(
        Numeric(21, 2), nullable=False
    )


class ReceiptPayment(Base):
    __tablename__ = "receipt_payments"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    receipt_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("receipts.id", ondelete="RESTRICT"),
        nullable=False,
    )
    money_type: Mapped[str] = mapped_column(String(20), nullable=False)
    payment_amount: Mapped[Decimal] = mapped_column(Numeric(21, 2), nullable=False)

from __future__ import annotations

from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    Time,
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


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        UniqueConstraint("email", name="uq_accounts_email"),
        UniqueConstraint("business_id", name="uq_accounts_business_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    email: Mapped[str] = mapped_column(String(320), nullable=False)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    name: Mapped[str | None] = mapped_column(String(200))
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    failed_login_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class ApiKey(Base):
    __tablename__ = "api_keys"
    __table_args__ = (
        CheckConstraint("scope IN ('business', 'device')", name="ck_api_key_scope"),
        Index("ix_api_keys_business_id", "business_id"),
        UniqueConstraint("key_prefix", name="uq_api_keys_key_prefix"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    device_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("devices.id", ondelete="CASCADE")
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    key_prefix: Mapped[str] = mapped_column(String(16), nullable=False)
    key_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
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
    branch_name: Mapped[str | None] = mapped_column(String(200))
    branch_address: Mapped[dict[str, object] | None] = mapped_column(JSON)
    branch_contacts: Mapped[dict[str, object] | None] = mapped_column(JSON)
    operating_mode: Mapped[str | None] = mapped_column(String(20))
    day_max_hrs: Mapped[int | None] = mapped_column(Integer)
    day_end_notify_hrs: Mapped[int | None] = mapped_column(Integer)
    qr_url: Mapped[str | None] = mapped_column(Text)
    certificate_valid_till: Mapped[date | None] = mapped_column(Date)
    ping_interval_min: Mapped[int | None] = mapped_column(Integer)
    last_ping_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    config_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    day_open_time_local: Mapped[time | None] = mapped_column(Time(timezone=False))
    current_fiscal_day_no: Mapped[int | None] = mapped_column(Integer)
    last_receipt_counter: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    last_receipt_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    active_key_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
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
    open_acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    reconciliation_mode: Mapped[str | None] = mapped_column(String(20))
    closing_error_code: Mapped[str | None] = mapped_column(String(40))
    last_receipt_counter: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    fdms_signature: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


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
        Index("ix_receipts_original_receipt_id", "original_receipt_id"),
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
    original_receipt_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "receipts.id",
            ondelete="RESTRICT",
            name="fk_receipts_original_receipt_id_receipts",
        ),
    )
    receipt_global_no: Mapped[int] = mapped_column(BigInteger, nullable=False)
    receipt_counter: Mapped[int] = mapped_column(Integer, nullable=False)
    invoice_no: Mapped[str] = mapped_column(String(50), nullable=False)
    receipt_type: Mapped[str] = mapped_column(String(20), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    receipt_total: Mapped[Decimal] = mapped_column(Numeric(21, 2), nullable=False)
    request_hash: Mapped[bytes] = mapped_column(LargeBinary(32), nullable=False)
    request_payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    signed_payload: Mapped[dict[str, object] | None] = mapped_column(JSON)
    signing_string: Mapped[str | None] = mapped_column(Text)
    receipt_hash: Mapped[bytes | None] = mapped_column(LargeBinary(32))
    device_signature: Mapped[bytes | None] = mapped_column(LargeBinary)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    fdms_receipt_id: Mapped[int | None] = mapped_column(BigInteger)
    receipt_date_local: Mapped[datetime] = mapped_column(
        DateTime(timezone=False), nullable=False
    )
    lines_tax_inclusive: Mapped[bool] = mapped_column(Boolean, nullable=False)
    print_form: Mapped[str] = mapped_column(String(20), nullable=False)
    receipt_notes: Mapped[str | None] = mapped_column(Text)
    buyer: Mapped[dict[str, object] | None] = mapped_column(JSON)
    credit_debit_ref: Mapped[dict[str, object] | None] = mapped_column(JSON)
    verification_code: Mapped[str | None] = mapped_column(String(19))
    qr_data: Mapped[str | None] = mapped_column(String(16))
    submit_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    claim_token: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[dict[str, object] | None] = mapped_column(JSON)
    fdms_server_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fdms_signature: Mapped[bytes | None] = mapped_column(LargeBinary)
    validation_color: Mapped[str | None] = mapped_column(String(10))
    validation_errors: Mapped[list[dict[str, object]] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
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


class DeviceKey(Base):
    __tablename__ = "device_keys"
    __table_args__ = (
        CheckConstraint("kind IN ('managed', 'external')", name="ck_device_key_kind"),
        CheckConstraint(
            "algorithm IN ('ecdsa-p256', 'rsa-2048')",
            name="ck_device_key_algorithm",
        ),
        Index(
            "uq_device_keys_one_active",
            "device_id",
            unique=True,
            postgresql_where=text("active"),
            sqlite_where=text("active"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    device_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
    )
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    algorithm: Mapped[str] = mapped_column(String(32), nullable=False)
    public_key_pem: Mapped[str] = mapped_column(Text, nullable=False)
    encrypted_private_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    key_nonce: Mapped[bytes | None] = mapped_column(LargeBinary)
    encrypted_data_key: Mapped[bytes | None] = mapped_column(LargeBinary)
    master_key_version: Mapped[str | None] = mapped_column(String(50))
    certificate_pem: Mapped[str | None] = mapped_column(Text)
    certificate_thumbprint: Mapped[str | None] = mapped_column(String(128))
    certificate_valid_till: Mapped[date | None] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    retired_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DeviceTax(Base):
    __tablename__ = "device_taxes"
    __table_args__ = (
        UniqueConstraint("device_id", "tax_id", "valid_from"),
        Index("ix_device_taxes_device_id", "device_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    device_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
    )
    tax_id: Mapped[int] = mapped_column(Integer, nullable=False)
    tax_name: Mapped[str] = mapped_column(String(200), nullable=False)
    tax_percent: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    tax_code: Mapped[str | None] = mapped_column(String(1))
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_till: Mapped[date | None] = mapped_column(Date)


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('Critical', 'Warning', 'Info')",
            name="ck_alert_severity",
        ),
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved')",
            name="ck_alert_status",
        ),
        Index(
            "uq_alerts_one_open_per_device_type",
            "device_id",
            "type",
            unique=True,
            postgresql_where=text("status = 'open'"),
            sqlite_where=text("status = 'open'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    device_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="CASCADE"),
        nullable=False,
    )
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    opened_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    details: Mapped[dict[str, object] | None] = mapped_column(JSON)
    last_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AlertContact(Base):
    __tablename__ = "alert_contacts"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    address: Mapped[str] = mapped_column(String(320), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class WebhookEndpoint(Base):
    __tablename__ = "webhook_endpoints"
    __table_args__ = (Index("ix_webhook_endpoints_business_id", "business_id"),)

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    url: Mapped[str] = mapped_column(Text, nullable=False)
    secret_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    events: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class WebhookDelivery(Base):
    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'delivered', 'failed')",
            name="ck_webhook_delivery_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    endpoint_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("webhook_endpoints.id", ondelete="CASCADE"),
        nullable=False,
    )
    event: Mapped[str] = mapped_column(String(60), nullable=False)
    payload: Mapped[dict[str, object]] = mapped_column(JSON, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_response_code: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class ZimraCall(Base):
    __tablename__ = "zimra_calls"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    device_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("devices.id", ondelete="RESTRICT"),
        nullable=False,
    )
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    operation_id: Mapped[str | None] = mapped_column(String(100))
    http_status: Mapped[int | None] = mapped_column(Integer)
    error_code: Mapped[str | None] = mapped_column(String(100))
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )
    actor_type: Mapped[str] = mapped_column(String(30), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(100), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    device_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("devices.id", ondelete="SET NULL")
    )
    details: Mapped[dict[str, object] | None] = mapped_column(JSON)
    ip: Mapped[str | None] = mapped_column(String(45))


class TaxClearanceCertificate(Base):
    __tablename__ = "tax_clearance_certificates"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'revoked')",
            name="ck_tax_clearance_certificate_status",
        ),
        Index("ix_tax_clearance_certificates_business_id", "business_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    certificate_number: Mapped[str] = mapped_column(String(64), nullable=False)
    tax_year: Mapped[int] = mapped_column(Integer, nullable=False)
    issued_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date] = mapped_column(Date, nullable=False)
    verification_code: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    notes: Mapped[str | None] = mapped_column(Text)
    document_filename: Mapped[str | None] = mapped_column(String(255))
    document_content_type: Mapped[str | None] = mapped_column(String(100))
    document_bytes: Mapped[bytes | None] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )


class ComplianceObligation(Base):
    __tablename__ = "compliance_obligations"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'completed')",
            name="ck_compliance_obligation_status",
        ),
        Index("ix_compliance_obligations_business_id", "business_id"),
    )

    id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid4
    )
    business_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("businesses.id", ondelete="CASCADE"),
        nullable=False,
    )
    obligation_type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    period_label: Mapped[str] = mapped_column(String(60), nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
    )

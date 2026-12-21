from __future__ import annotations

import base64
import binascii
import hmac
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
)
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.accounts import (
    AccountConflictError,
    AccountLinkError,
    AccountService,
)
from zimfiscit.alert_delivery import (
    ALLOWED_WEBHOOK_EVENTS,
    AlertDeliveryService,
    generate_webhook_secret,
)
from zimfiscit.api_keys import ApiKeyPrincipal, ApiKeyRecord, ApiKeyScope, ApiKeyService
from zimfiscit.audit import record_audit_log
from zimfiscit.config import Settings
from zimfiscit.dashboard_auth import authenticate_dashboard_token
from zimfiscit.models import (
    Alert,
    AlertContact,
    AuditLog,
    Business,
    ComplianceObligation,
    Device,
    DeviceTax,
    FiscalDay,
    FiscalDayCounter,
    Receipt,
    ReceiptLine,
    ReceiptPayment,
    ReceiptTax,
    TaxClearanceCertificate,
    WebhookDelivery,
    WebhookEndpoint,
)
from zimfiscit.observability import ApiError
from zimfiscit.receipt_service import (
    ReceiptConflictError,
    ReceiptStateError,
    ReceiptSubmissionService,
    ReceiptValidationError,
)
from zimfiscit.tax_clearance import (
    ALLOWED_OBLIGATION_TYPES,
    compute_tax_clearance_warnings,
    days_until_expiry,
    effective_certificate_status,
    effective_obligation_status,
)
from zimfiscit.validation import (
    Buyer,
    ReceiptDraft,
    ReceiptType,
)
from zimfiscit.validation import (
    ReceiptLine as DraftLine,
)
from zimfiscit.validation import (
    ReceiptPayment as DraftPayment,
)
from zimfiscit.validation import (
    ReceiptTax as DraftTax,
)

router = APIRouter(prefix="/api/v1")
bearer_scheme = HTTPBearer(auto_error=False)
AmountString = Annotated[StrictStr, Field(min_length=1, max_length=32)]
PercentString = Annotated[StrictStr, Field(min_length=1, max_length=8)]


class DeviceStatus(StrEnum):
    PENDING = "pending"
    ACTIVE = "active"
    BLOCKED = "blocked"
    ERROR = "error"


class DeviceEnvironment(StrEnum):
    TEST = "test"
    PRODUCTION = "production"


class ReceiptStatus(StrEnum):
    QUEUED = "queued"
    SIGNED = "signed"
    SUBMITTING = "submitting"
    ACCEPTED = "accepted"
    FAILED = "failed"


class ValidationColor(StrEnum):
    GREEN = "Green"
    YELLOW = "Yellow"
    RED = "Red"
    GREY = "Grey"


class FiscalDayStatus(StrEnum):
    CLOSED = "Closed"
    OPENED = "Opened"
    CLOSE_INITIATED = "CloseInitiated"
    CLOSE_FAILED = "CloseFailed"


class AlertStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    RESOLVED = "resolved"


class BusinessProfileResponse(BaseModel):
    id: UUID
    name: str
    tin: str
    vat_number: str | None


class ApiKeySummaryResponse(BaseModel):
    id: UUID
    name: str
    scope: ApiKeyScope
    device_id: UUID | None
    key_prefix: str
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiKeyCreatedResponse(ApiKeySummaryResponse):
    token: str


class ApiKeyCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: StrictStr = Field(min_length=1, max_length=100)
    scope: ApiKeyScope
    device_id: UUID | None = None


class DashboardLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: StrictStr = Field(min_length=3, max_length=320)
    password: StrictStr = Field(min_length=1, max_length=1024)


class DashboardSignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: StrictStr = Field(min_length=3, max_length=320)
    password: StrictStr = Field(min_length=12, max_length=1024)
    name: StrictStr | None = Field(default=None, max_length=200)
    business_name: StrictStr = Field(min_length=1, max_length=200)
    tin: StrictStr = Field(min_length=10, max_length=10)
    vat_number: StrictStr | None = Field(default=None, max_length=9)


class DashboardLoginResponse(BaseModel):
    subject: str
    email: str
    name: str | None


class DeviceResponse(BaseModel):
    id: UUID
    environment: str
    status: DeviceStatus
    zimra_device_id: int
    serial_no: str
    model_name: str
    model_version: str
    branch_name: str | None
    branch_address: dict[str, object] | None
    branch_contacts: dict[str, object] | None
    operating_mode: str | None
    day_max_hrs: int | None
    day_end_notify_hrs: int | None
    certificate_valid_till: date | None
    last_ping_at: datetime | None
    config_synced_at: datetime | None


class DeviceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    environment: DeviceEnvironment = DeviceEnvironment.TEST
    zimra_device_id: StrictInt = Field(gt=0)
    serial_no: StrictStr = Field(min_length=1, max_length=20)
    model_name: StrictStr = Field(min_length=1, max_length=100)
    model_version: StrictStr = Field(min_length=1, max_length=50)
    branch_name: StrictStr | None = Field(default=None, max_length=200)
    branch_address: dict[str, object] | None = None
    branch_contacts: dict[str, object] | None = None
    operating_mode: StrictStr | None = Field(default=None, max_length=20)
    day_max_hrs: StrictInt | None = Field(default=None, ge=1, le=168)
    day_end_notify_hrs: StrictInt | None = Field(default=None, ge=1, le=168)


class DeviceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    serial_no: StrictStr | None = Field(default=None, min_length=1, max_length=20)
    model_name: StrictStr | None = Field(default=None, min_length=1, max_length=100)
    model_version: StrictStr | None = Field(default=None, min_length=1, max_length=50)
    branch_name: StrictStr | None = Field(default=None, max_length=200)
    branch_address: dict[str, object] | None = None
    branch_contacts: dict[str, object] | None = None
    operating_mode: StrictStr | None = Field(default=None, max_length=20)
    day_max_hrs: StrictInt | None = Field(default=None, ge=1, le=168)
    day_end_notify_hrs: StrictInt | None = Field(default=None, ge=1, le=168)


class FiscalDaySummaryResponse(BaseModel):
    id: UUID
    device_id: UUID
    fiscal_day_no: int
    status: FiscalDayStatus
    opened_at_local: datetime | None
    closed_at_local: datetime | None
    day_max_hrs: int | None
    hours_left: float | None
    receipt_count: int
    red_receipt_count: int
    grey_receipt_count: int
    counters_provisional: bool


class FiscalDayCounterResponse(BaseModel):
    counter_type: str
    currency: str
    tax_id: int | None
    tax_percent: str | None
    money_type: str | None
    value: str


class FiscalDayCountersResponse(BaseModel):
    fiscal_day_id: UUID
    counters_provisional: bool
    items: list[FiscalDayCounterResponse]


class FiscalDayPageResponse(BaseModel):
    items: list[FiscalDaySummaryResponse]
    next_cursor: str | None


class AlertResponse(BaseModel):
    id: UUID
    device_id: UUID
    type: str
    severity: str
    status: AlertStatus
    opened_at: datetime
    acknowledged_at: datetime | None
    resolved_at: datetime | None
    details: dict[str, object] | None


class AlertPageResponse(BaseModel):
    items: list[AlertResponse]
    next_cursor: str | None


class AlertContactCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: StrictStr = Field(default="email", min_length=1, max_length=16)
    address: StrictStr = Field(min_length=3, max_length=320)


class AlertContactResponse(BaseModel):
    id: UUID
    channel: str
    address: str
    active: bool


class WebhookEndpointCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    url: StrictStr = Field(min_length=8, max_length=2000)
    events: list[StrictStr] = Field(min_length=1, max_length=10)


class WebhookEndpointResponse(BaseModel):
    id: UUID
    url: str
    events: list[str]
    active: bool


class WebhookEndpointCreatedResponse(WebhookEndpointResponse):
    secret: str


class WebhookDeliveryResponse(BaseModel):
    id: UUID
    endpoint_id: UUID
    event: str
    status: str
    attempts: int
    last_response_code: int | None
    next_attempt_at: datetime | None
    created_at: datetime


class AuditLogResponse(BaseModel):
    id: UUID
    at: datetime
    actor_type: str
    actor_id: str
    action: str
    device_id: UUID | None
    details: dict[str, object] | None


class TaxClearanceCertificateCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    certificate_number: StrictStr = Field(min_length=1, max_length=64)
    tax_year: StrictInt = Field(ge=2020, le=2100)
    issued_date: date
    expiry_date: date
    verification_code: StrictStr | None = Field(default=None, max_length=100)
    notes: StrictStr | None = Field(default=None, max_length=1000)


class TaxClearanceCertificateResponse(BaseModel):
    id: UUID
    certificate_number: str
    tax_year: int
    issued_date: date
    expiry_date: date
    verification_code: str | None
    status: str
    effective_status: str
    days_until_expiry: int
    notes: str | None
    has_document: bool
    document_filename: str | None
    created_at: datetime


class ComplianceObligationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    obligation_type: StrictStr = Field(min_length=1, max_length=40)
    title: StrictStr = Field(min_length=1, max_length=200)
    period_label: StrictStr = Field(min_length=1, max_length=60)
    due_date: date
    notes: StrictStr | None = Field(default=None, max_length=1000)


class ComplianceObligationResponse(BaseModel):
    id: UUID
    obligation_type: str
    title: str
    period_label: str
    due_date: date
    status: str
    effective_status: str
    completed_at: datetime | None
    notes: str | None
    created_at: datetime


class TaxClearanceWarningResponse(BaseModel):
    code: str
    severity: str
    title: str
    detail: str


class TaxClearanceOverviewResponse(BaseModel):
    as_of: date
    certificates: list[TaxClearanceCertificateResponse]
    obligations: list[ComplianceObligationResponse]
    warnings: list[TaxClearanceWarningResponse]


class TaxPeriodCurrencySummaryResponse(BaseModel):
    currency: str
    receipt_count: int
    queued_count: int
    accepted_count: int
    gross_sales: str


class TaxPeriodBreakdownResponse(BaseModel):
    currency: str
    tax_code: str | None
    tax_percent: str | None
    tax_amount: str
    sales_amount_with_tax: str


class TaxClearancePeriodSummaryResponse(BaseModel):
    from_date: date
    to_date: date
    provisional: bool
    zimra_verified: bool
    currencies: list[TaxPeriodCurrencySummaryResponse]
    tax_breakdown: list[TaxPeriodBreakdownResponse]


class ReceiptSummaryResponse(BaseModel):
    id: UUID
    status: ReceiptStatus
    type: str
    invoice_no: str
    device_id: UUID
    fiscal_day_no: int
    receipt_counter: int
    receipt_global_no: int
    receipt_date_local: datetime
    currency: str
    total: str
    validation_color: ValidationColor | None
    created_at: datetime


class ReceiptLineResponse(BaseModel):
    line_no: int
    type: str
    hs_code: str | None
    name: str
    price: str | None
    quantity: str
    total: str
    tax_code: str | None
    tax_percent: str | None
    tax_id: int


class ReceiptTaxResponse(BaseModel):
    tax_id: int
    tax_code: str | None
    tax_percent: str | None
    tax_amount: str
    sales_amount_with_tax: str


class ReceiptPaymentResponse(BaseModel):
    method: str
    amount: str


class FdmsReceiptResponse(BaseModel):
    receipt_id: int | None
    server_date: datetime | None
    validation_color: ValidationColor | None
    validation_errors: list[dict[str, object]] | None


class ReceiptDetailResponse(ReceiptSummaryResponse):
    lines: list[ReceiptLineResponse]
    taxes: list[ReceiptTaxResponse]
    payments: list[ReceiptPaymentResponse]
    notes: str | None
    buyer: dict[str, object] | None
    credit_debit_ref: dict[str, object] | None
    verification_code: str | None
    qr_data: str | None
    fdms: FdmsReceiptResponse | None


class ReceiptPageResponse(BaseModel):
    items: list[ReceiptSummaryResponse]
    next_cursor: str | None


class StrictRequestModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddressInput(StrictRequestModel):
    province: StrictStr | None = None
    city: StrictStr | None = None
    street: StrictStr | None = None
    house_no: StrictStr | None = None


class ContactsInput(StrictRequestModel):
    email: StrictStr | None = None
    phone: StrictStr | None = None


class BuyerInput(StrictRequestModel):
    register_name: StrictStr | None = None
    trade_name: StrictStr | None = None
    tin: StrictStr | None = None
    vat_number: StrictStr | None = None
    address: AddressInput | None = None
    contacts: ContactsInput | None = None


class ReceiptLineInput(StrictRequestModel):
    type: StrictStr
    hs_code: StrictStr | None = None
    name: StrictStr
    quantity: AmountString
    unit_price: AmountString
    total: AmountString
    tax_id: StrictInt
    tax_code: StrictStr | None = None
    tax_percent: PercentString | None = None


class ReceiptTaxInput(StrictRequestModel):
    tax_id: StrictInt
    tax_code: StrictStr | None = None
    tax_percent: PercentString | None = None
    tax_amount: AmountString
    sales_amount_with_tax: AmountString


class ReceiptPaymentInput(StrictRequestModel):
    method: StrictStr
    amount: AmountString


class CreditDebitReferenceInput(StrictRequestModel):
    receipt_id: StrictStr | None = None
    zimra_receipt_id: StrictInt | None = None


class ReceiptCreateRequest(StrictRequestModel):
    type: ReceiptType
    invoice_no: StrictStr
    currency: StrictStr
    prices_include_tax: StrictBool = True
    receipt_date_local: StrictStr | None = None
    lines: list[ReceiptLineInput]
    taxes: list[ReceiptTaxInput] = Field(default_factory=list)
    payments: list[ReceiptPaymentInput]
    buyer: BuyerInput | None = None
    notes: StrictStr | None = None
    print_form: StrictStr = "Receipt48"
    credit_debit_ref: CreditDebitReferenceInput | None = None


def _device_response(device: Device) -> DeviceResponse:
    return DeviceResponse(
        id=device.id,
        environment=device.environment,
        status=DeviceStatus(device.status),
        zimra_device_id=device.zimra_device_id,
        serial_no=device.serial_no,
        model_name=device.model_name,
        model_version=device.model_version,
        branch_name=device.branch_name,
        branch_address=device.branch_address,
        branch_contacts=device.branch_contacts,
        operating_mode=device.operating_mode,
        day_max_hrs=device.day_max_hrs,
        day_end_notify_hrs=device.day_end_notify_hrs,
        certificate_valid_till=device.certificate_valid_till,
        last_ping_at=device.last_ping_at,
        config_synced_at=device.config_synced_at,
    )


def _utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _resource_cursor(created_at: datetime, resource_id: UUID) -> str:
    value = f"{_utc_datetime(created_at).isoformat()}|{resource_id}".encode("ascii")
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _receipt_cursor(receipt: Receipt) -> str:
    return _resource_cursor(receipt.created_at, receipt.id)


def _fiscal_day_cursor(fiscal_day: FiscalDay) -> str:
    return _resource_cursor(fiscal_day.created_at, fiscal_day.id)


def _alert_cursor(alert: Alert) -> str:
    return _resource_cursor(alert.opened_at, alert.id)


def _parse_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        encoded = cursor.encode("ascii")
        padded = encoded + b"=" * (-len(encoded) % 4)
        decoded = base64.b64decode(padded, altchars=b"-_", validate=True).decode(
            "ascii"
        )
        created_at_text, receipt_id_text = decoded.split("|", maxsplit=1)
        created_at = datetime.fromisoformat(created_at_text)
        if created_at.tzinfo is None:
            raise ValueError("Cursor timestamp must include a timezone.")
        return created_at.astimezone(UTC), UUID(receipt_id_text)
    except (binascii.Error, UnicodeDecodeError, ValueError) as error:
        raise ApiError(
            status_code=400,
            code="INVALID_CURSOR",
            title="Invalid pagination cursor",
            detail="The pagination cursor is invalid.",
            field="cursor",
        ) from error


def _receipt_summary(receipt: Receipt, fiscal_day_no: int) -> ReceiptSummaryResponse:
    validation_color = (
        ValidationColor(receipt.validation_color)
        if receipt.validation_color is not None
        else None
    )
    return ReceiptSummaryResponse(
        id=receipt.id,
        status=ReceiptStatus(receipt.status),
        type=receipt.receipt_type,
        invoice_no=receipt.invoice_no,
        device_id=receipt.device_id,
        fiscal_day_no=fiscal_day_no,
        receipt_counter=receipt.receipt_counter,
        receipt_global_no=receipt.receipt_global_no,
        receipt_date_local=receipt.receipt_date_local,
        currency=receipt.currency,
        total=format(receipt.receipt_total, "f"),
        validation_color=validation_color,
        created_at=_utc_datetime(receipt.created_at),
    )


def _alert_response(alert: Alert) -> AlertResponse:
    return AlertResponse(
        id=alert.id,
        device_id=alert.device_id,
        type=alert.type,
        severity=alert.severity,
        status=AlertStatus(alert.status),
        opened_at=_utc_datetime(alert.opened_at),
        acknowledged_at=(
            _utc_datetime(alert.acknowledged_at)
            if alert.acknowledged_at is not None
            else None
        ),
        resolved_at=(
            _utc_datetime(alert.resolved_at) if alert.resolved_at is not None else None
        ),
        details=alert.details,
    )


def _fiscal_day_summaries(
    session: Session,
    rows: list[tuple[FiscalDay, Device]],
) -> list[FiscalDaySummaryResponse]:
    if not rows:
        return []

    day_ids = [day.id for day, _ in rows]
    count_rows = session.execute(
        select(
            Receipt.fiscal_day_id,
            func.count(Receipt.id),
            func.count(Receipt.id).filter(Receipt.validation_color == "Red"),
            func.count(Receipt.id).filter(Receipt.validation_color == "Grey"),
        )
        .where(Receipt.fiscal_day_id.in_(day_ids))
        .group_by(Receipt.fiscal_day_id)
    ).all()
    counts_by_day = {
        fiscal_day_id: (total, red, grey)
        for fiscal_day_id, total, red, grey in count_rows
    }

    summaries: list[FiscalDaySummaryResponse] = []
    for fiscal_day, device in rows:
        receipt_count, red_count, grey_count = counts_by_day.get(
            fiscal_day.id,
            (0, 0, 0),
        )
        hours_left = None
        if (
            fiscal_day.status == FiscalDayStatus.OPENED.value
            and fiscal_day.opened_at_local is not None
            and device.day_max_hrs is not None
            and device.day_max_hrs > 0
        ):
            day_end_local = fiscal_day.opened_at_local + timedelta(
                hours=device.day_max_hrs
            )
            remaining_hours = (
                day_end_local - _harare_now_local()
            ).total_seconds() / 3600
            hours_left = round(
                min(float(device.day_max_hrs), max(0.0, remaining_hours)),
                1,
            )

        summaries.append(
            FiscalDaySummaryResponse(
                id=fiscal_day.id,
                device_id=device.id,
                fiscal_day_no=fiscal_day.fiscal_day_no,
                status=FiscalDayStatus(fiscal_day.status),
                opened_at_local=fiscal_day.opened_at_local,
                closed_at_local=fiscal_day.closed_at_local,
                day_max_hrs=device.day_max_hrs,
                hours_left=hours_left,
                receipt_count=receipt_count,
                red_receipt_count=red_count,
                grey_receipt_count=grey_count,
                counters_provisional=True,
            )
        )
    return summaries


def _receipt_detail(
    session: Session,
    receipt: Receipt,
    fiscal_day_no: int,
) -> ReceiptDetailResponse:
    lines = session.scalars(
        select(ReceiptLine)
        .where(ReceiptLine.receipt_id == receipt.id)
        .order_by(ReceiptLine.line_no)
    ).all()
    taxes = session.scalars(
        select(ReceiptTax)
        .where(ReceiptTax.receipt_id == receipt.id)
        .order_by(ReceiptTax.tax_id, ReceiptTax.tax_code)
    ).all()
    payments = session.scalars(
        select(ReceiptPayment)
        .where(ReceiptPayment.receipt_id == receipt.id)
        .order_by(ReceiptPayment.id)
    ).all()
    summary = _receipt_summary(receipt, fiscal_day_no)
    fdms_result = None
    if (
        receipt.fdms_receipt_id is not None
        or receipt.fdms_server_date is not None
        or receipt.validation_color is not None
        or receipt.validation_errors is not None
    ):
        fdms_result = FdmsReceiptResponse(
            receipt_id=receipt.fdms_receipt_id,
            server_date=(
                _utc_datetime(receipt.fdms_server_date)
                if receipt.fdms_server_date is not None
                else None
            ),
            validation_color=(
                ValidationColor(receipt.validation_color)
                if receipt.validation_color is not None
                else None
            ),
            validation_errors=receipt.validation_errors,
        )
    return ReceiptDetailResponse(
        **summary.model_dump(),
        lines=[
            ReceiptLineResponse(
                line_no=line.line_no,
                type=line.line_type,
                hs_code=line.hs_code,
                name=line.name,
                price=format(line.price, "f") if line.price is not None else None,
                quantity=format(line.quantity, "f"),
                total=format(line.line_total, "f"),
                tax_code=line.tax_code,
                tax_percent=(
                    format(line.tax_percent, "f")
                    if line.tax_percent is not None
                    else None
                ),
                tax_id=line.tax_id,
            )
            for line in lines
        ],
        taxes=[
            ReceiptTaxResponse(
                tax_id=tax.tax_id,
                tax_code=tax.tax_code,
                tax_percent=(
                    format(tax.tax_percent, "f")
                    if tax.tax_percent is not None
                    else None
                ),
                tax_amount=format(tax.tax_amount, "f"),
                sales_amount_with_tax=format(tax.sales_amount_with_tax, "f"),
            )
            for tax in taxes
        ],
        payments=[
            ReceiptPaymentResponse(
                method=payment.money_type,
                amount=format(payment.payment_amount, "f"),
            )
            for payment in payments
        ],
        notes=receipt.receipt_notes,
        buyer=receipt.buyer,
        credit_debit_ref=receipt.credit_debit_ref,
        verification_code=receipt.verification_code,
        qr_data=receipt.qr_data,
        fdms=fdms_result,
    )


def _request_decimal(value: str, field: str) -> Decimal:
    try:
        return Decimal(value)
    except InvalidOperation as error:
        raise ApiError(
            status_code=422,
            code="INVALID_DECIMAL",
            title="Receipt is invalid",
            detail="Amount fields must contain decimal strings.",
            field=field,
        ) from error


def _receipt_date(value: str | None) -> datetime:
    if value is not None:
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError as error:
            raise ApiError(
                status_code=422,
                code="INVALID_RECEIPT_DATE",
                title="Receipt is invalid",
                detail="receipt_date_local must be an ISO 8601 local date-time.",
                field="receipt_date_local",
            ) from error
        if parsed.tzinfo is not None:
            raise ApiError(
                status_code=422,
                code="INVALID_RECEIPT_DATE",
                title="Receipt is invalid",
                detail="receipt_date_local must not include a timezone.",
                field="receipt_date_local",
            )
        return parsed

    return _harare_now_local()


def _harare_now_local() -> datetime:
    try:
        return datetime.now(ZoneInfo("Africa/Harare")).replace(tzinfo=None)
    except ZoneInfoNotFoundError as error:
        raise ApiError(
            status_code=503,
            code="TIMEZONE_NOT_CONFIGURED",
            title="Service is not ready",
            detail="Zimbabwe local time is unavailable.",
        ) from error


def _validate_configured_tax(
    requested_code: str | None,
    requested_percent: str | None,
    configured_tax: DeviceTax,
    field: str,
) -> None:
    if requested_code is not None and requested_code != configured_tax.tax_code:
        raise ApiError(
            status_code=422,
            code="TAX_CONFIGURATION_MISMATCH",
            title="Receipt tax configuration is invalid",
            detail="Tax code must match the device configuration.",
            field=f"{field}.tax_code",
        )
    if requested_percent is not None:
        percent = _request_decimal(requested_percent, f"{field}.tax_percent")
        if percent != configured_tax.tax_percent:
            raise ApiError(
                status_code=422,
                code="TAX_CONFIGURATION_MISMATCH",
                title="Receipt tax configuration is invalid",
                detail="Tax percentage must match the device configuration.",
                field=f"{field}.tax_percent",
            )


def _receipt_draft(
    request: ReceiptCreateRequest,
    *,
    business: Business,
    device_id: UUID,
    session: Session,
    receipt_date_local: datetime,
) -> ReceiptDraft:
    tax_ids = {
        *(line.tax_id for line in request.lines),
        *(tax.tax_id for tax in request.taxes),
    }
    configured_taxes = session.scalars(
        select(DeviceTax)
        .where(
            DeviceTax.device_id == device_id,
            DeviceTax.tax_id.in_(tax_ids),
            DeviceTax.valid_from <= receipt_date_local.date(),
            or_(
                DeviceTax.valid_till.is_(None),
                DeviceTax.valid_till >= receipt_date_local.date(),
            ),
        )
        .order_by(DeviceTax.valid_from.desc())
    ).all()
    tax_by_id: dict[int, DeviceTax] = {}
    for configured_tax in configured_taxes:
        tax_by_id.setdefault(configured_tax.tax_id, configured_tax)

    lines: list[DraftLine] = []
    for index, line in enumerate(request.lines):
        configured_for_line = tax_by_id.get(line.tax_id)
        if configured_for_line is None:
            raise ApiError(
                status_code=422,
                code="TAX_CONFIGURATION_MISMATCH",
                title="Receipt tax configuration is invalid",
                detail=(
                    "Tax ID must match the device configuration for the receipt date."
                ),
                field=f"lines[{index}].tax_id",
            )
        _validate_configured_tax(
            line.tax_code,
            line.tax_percent,
            configured_for_line,
            f"lines[{index}]",
        )
        lines.append(
            DraftLine(
                total=_request_decimal(line.total, f"lines[{index}].total"),
                hs_code=line.hs_code,
                tax_percent=configured_for_line.tax_percent,
                line_type=line.type,
                name=line.name,
                price=_request_decimal(line.unit_price, f"lines[{index}].unit_price"),
                quantity=_request_decimal(line.quantity, f"lines[{index}].quantity"),
                tax_id=line.tax_id,
                tax_code=configured_for_line.tax_code,
            )
        )

    taxes: list[DraftTax] = []
    total = Decimal("0.00")
    for index, tax in enumerate(request.taxes):
        configured_for_summary = tax_by_id.get(tax.tax_id)
        if configured_for_summary is None:
            raise ApiError(
                status_code=422,
                code="TAX_CONFIGURATION_MISMATCH",
                title="Receipt tax configuration is invalid",
                detail=(
                    "Tax ID must match the device configuration for the receipt date."
                ),
                field=f"taxes[{index}].tax_id",
            )
        _validate_configured_tax(
            tax.tax_code,
            tax.tax_percent,
            configured_for_summary,
            f"taxes[{index}]",
        )
        tax_amount = _request_decimal(tax.tax_amount, f"taxes[{index}].tax_amount")
        sales_amount = _request_decimal(
            tax.sales_amount_with_tax,
            f"taxes[{index}].sales_amount_with_tax",
        )
        total += sales_amount
        taxes.append(
            DraftTax(
                sales_amount_with_tax=sales_amount,
                tax_amount=tax_amount,
                tax_id=tax.tax_id,
                tax_code=configured_for_summary.tax_code,
                tax_percent=configured_for_summary.tax_percent,
            )
        )
    if not request.taxes:
        total = sum((line.total for line in lines), Decimal("0.00"))

    buyer = None
    if request.buyer is not None:
        buyer = Buyer(
            register_name=request.buyer.register_name,
            tin=request.buyer.tin,
            trade_name=request.buyer.trade_name,
            vat_number=request.buyer.vat_number,
            address=(
                request.buyer.address.model_dump(exclude_none=True)
                if request.buyer.address is not None
                else None
            ),
            contacts=(
                request.buyer.contacts.model_dump(exclude_none=True)
                if request.buyer.contacts is not None
                else None
            ),
        )

    reference = None
    if request.credit_debit_ref is not None:
        internal_reference = request.credit_debit_ref.receipt_id
        fdms_reference = request.credit_debit_ref.zimra_receipt_id
        if (internal_reference is None) == (fdms_reference is None):
            raise ApiError(
                status_code=422,
                code="INVALID_CREDIT_DEBIT_REFERENCE",
                title="Receipt reference is invalid",
                detail="Provide exactly one receipt_id or zimra_receipt_id.",
                field="credit_debit_ref",
            )
        reference = (
            internal_reference
            if internal_reference is not None
            else str(fdms_reference)
        )

    return ReceiptDraft(
        receipt_type=request.type,
        invoice_no=request.invoice_no,
        currency=request.currency,
        total=total,
        lines=tuple(lines),
        taxes=tuple(taxes),
        payments=tuple(
            DraftPayment(
                amount=_request_decimal(payment.amount, f"payments[{index}].amount"),
                money_type=payment.method,
            )
            for index, payment in enumerate(request.payments)
        ),
        vat_registered=business.vat_number is not None,
        prices_include_tax=request.prices_include_tax,
        print_form=request.print_form,
        buyer=buyer,
        notes=request.notes,
        credit_debit_ref=reference,
    )


def _session_factory(request: Request) -> sessionmaker[Session]:
    sessions = getattr(request.app.state, "session_factory", None)
    if not isinstance(sessions, sessionmaker):
        raise ApiError(
            status_code=503,
            code="DATABASE_NOT_CONFIGURED",
            title="Service is not ready",
            detail="The business API is not configured.",
        )
    return sessions


def _unauthorized() -> ApiError:
    return ApiError(
        status_code=401,
        code="INVALID_API_KEY",
        title="Authentication required",
        detail="A valid business API key is required.",
    )


_DASHBOARD_CLIENT_HEADER = "x-dashboard-bff-secret"


def _require_dashboard_bff_secret(request: Request) -> None:
    settings = getattr(request.app.state, "settings", None)
    dashboard_secret = (
        settings.dashboard_bff_secret if isinstance(settings, Settings) else None
    )
    if dashboard_secret is None:
        raise ApiError(
            status_code=503,
            code="DASHBOARD_AUTH_NOT_CONFIGURED",
            title="Sign-in is not configured",
            detail="Dashboard authentication is not configured.",
        )

    provided = request.headers.get(_DASHBOARD_CLIENT_HEADER, "")
    if not hmac.compare_digest(
        provided.encode("utf-8"), dashboard_secret.encode("utf-8")
    ):
        raise ApiError(
            status_code=401,
            code="INVALID_DASHBOARD_CLIENT",
            title="Authentication required",
            detail="The dashboard client could not be verified.",
        )


@router.post("/dashboard-auth/login", response_model=DashboardLoginResponse)
def dashboard_login(
    body: DashboardLoginRequest,
    request: Request,
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> DashboardLoginResponse:
    _require_dashboard_bff_secret(request)

    account = AccountService(sessions).authenticate(
        email=body.email,
        password=body.password,
    )
    if account is None:
        raise ApiError(
            status_code=401,
            code="INVALID_CREDENTIALS",
            title="Sign-in failed",
            detail="The email address or password is incorrect.",
        )
    return DashboardLoginResponse(
        subject=str(account.id),
        email=account.email,
        name=account.name,
    )


@router.post(
    "/dashboard-auth/signup",
    status_code=201,
    response_model=DashboardLoginResponse,
)
def dashboard_signup(
    body: DashboardSignupRequest,
    request: Request,
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> DashboardLoginResponse:
    _require_dashboard_bff_secret(request)

    try:
        account = AccountService(sessions).signup_with_business(
            email=body.email,
            password=body.password,
            name=body.name,
            business_name=body.business_name,
            tin=body.tin,
            vat_number=body.vat_number,
        )
    except AccountConflictError as error:
        raise ApiError(
            status_code=409,
            code="ACCOUNT_OR_BUSINESS_EXISTS",
            title="Account could not be created",
            detail=str(error),
        ) from error
    except AccountLinkError as error:
        raise ApiError(
            status_code=422,
            code="INVALID_SIGNUP_REQUEST",
            title="Sign-up request is invalid",
            detail=str(error),
        ) from error

    return DashboardLoginResponse(
        subject=str(account.id),
        email=account.email,
        name=account.name,
    )


def require_dashboard_principal(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
) -> ApiKeyPrincipal:
    if principal.api_key_id is not None or principal.device_id is not None:
        raise ApiError(
            status_code=403,
            code="DASHBOARD_SESSION_REQUIRED",
            title="Dashboard session required",
            detail="API key management requires a dashboard session.",
        )
    return principal


def _api_key_summary(record: ApiKeyRecord) -> ApiKeySummaryResponse:
    return ApiKeySummaryResponse(
        id=record.id,
        name=record.name,
        scope=record.scope,
        device_id=record.device_id,
        key_prefix=record.key_prefix,
        last_used_at=_utc_datetime(record.last_used_at)
        if record.last_used_at
        else None,
        revoked_at=_utc_datetime(record.revoked_at) if record.revoked_at else None,
        created_at=_utc_datetime(record.created_at),
    )


def _device_not_found() -> ApiError:
    return ApiError(
        status_code=404,
        code="DEVICE_NOT_FOUND",
        title="Device not found",
        detail="The device is not available to this API key.",
    )


def _fiscal_day_not_found() -> ApiError:
    return ApiError(
        status_code=404,
        code="FISCAL_DAY_NOT_FOUND",
        title="Fiscal day not found",
        detail="The fiscal day is not available to this API key.",
    )


def _alert_not_found() -> ApiError:
    return ApiError(
        status_code=404,
        code="ALERT_NOT_FOUND",
        title="Alert not found",
        detail="The alert is not available to this API key.",
    )


def _alert_transition_conflict(action: str, status: str) -> ApiError:
    return ApiError(
        status_code=409,
        code="ALERT_TRANSITION_CONFLICT",
        title="Alert transition is not allowed",
        detail=f"An alert in status '{status}' cannot be {action}.",
    )


def require_business_api_key(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
) -> ApiKeyPrincipal:
    sessions = _session_factory(request)
    if credentials is None or not credentials.credentials:
        raise _unauthorized()

    principal = ApiKeyService(sessions).authenticate(credentials.credentials)
    if principal is not None:
        return principal

    settings = getattr(request.app.state, "settings", None)
    dashboard_secret = (
        settings.dashboard_bff_secret if isinstance(settings, Settings) else None
    )
    if dashboard_secret is not None:
        principal = authenticate_dashboard_token(
            credentials.credentials,
            secret=dashboard_secret,
            sessions=sessions,
        )
        if principal is not None:
            return principal
    raise _unauthorized()


@router.get("/api-keys", response_model=list[ApiKeySummaryResponse])
def list_api_keys(
    principal: Annotated[ApiKeyPrincipal, Depends(require_dashboard_principal)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> list[ApiKeySummaryResponse]:
    records = ApiKeyService(sessions).list(business_id=principal.business_id)
    return [_api_key_summary(record) for record in records]


@router.post(
    "/api-keys",
    status_code=201,
    response_model=ApiKeyCreatedResponse,
)
def create_api_key(
    body: ApiKeyCreateRequest,
    principal: Annotated[ApiKeyPrincipal, Depends(require_dashboard_principal)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> ApiKeyCreatedResponse:
    service = ApiKeyService(sessions)
    try:
        issued = service.issue(
            business_id=principal.business_id,
            name=body.name,
            scope=body.scope,
            device_id=body.device_id,
        )
    except ValueError as error:
        raise ApiError(
            status_code=422,
            code="INVALID_API_KEY_REQUEST",
            title="API key request is invalid",
            detail=str(error),
        ) from error

    created = next(
        (
            record
            for record in service.list(business_id=principal.business_id)
            if record.id == issued.id
        ),
        None,
    )
    if created is None:
        raise ApiError(
            status_code=500,
            code="API_KEY_CREATE_FAILED",
            title="API key could not be loaded",
            detail="The API key was created but could not be read back.",
        )
    return ApiKeyCreatedResponse(
        **_api_key_summary(created).model_dump(), token=issued.token
    )


@router.delete("/api-keys/{api_key_id}", status_code=204)
def revoke_api_key(
    api_key_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_dashboard_principal)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> Response:
    revoked = ApiKeyService(sessions).revoke(
        business_id=principal.business_id,
        api_key_id=api_key_id,
    )
    if not revoked:
        raise ApiError(
            status_code=404,
            code="API_KEY_NOT_FOUND",
            title="API key not found",
            detail="The API key is not available to this business.",
        )
    return Response(status_code=204)


@router.get("/business", response_model=BusinessProfileResponse)
def get_business(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> BusinessProfileResponse:
    if principal.device_id is not None:
        raise ApiError(
            status_code=404,
            code="BUSINESS_NOT_FOUND",
            title="Business not found",
            detail="The business is not available to this API key.",
        )

    with sessions() as session:
        business = session.get(Business, principal.business_id)
        if business is None:
            raise ApiError(
                status_code=404,
                code="BUSINESS_NOT_FOUND",
                title="Business not found",
                detail="The business is not available to this API key.",
            )
        return BusinessProfileResponse(
            id=business.id,
            name=business.name,
            tin=business.tin,
            vat_number=business.vat_number,
        )


@router.get("/devices", response_model=list[DeviceResponse])
def list_devices(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    status: Annotated[DeviceStatus | None, Query()] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
) -> list[DeviceResponse]:
    statement = select(Device).where(Device.business_id == principal.business_id)
    if principal.device_id is not None:
        statement = statement.where(Device.id == principal.device_id)
    if status is not None:
        statement = statement.where(Device.status == status)
    if q is not None:
        search = f"%{q}%"
        statement = statement.where(
            or_(
                Device.serial_no.ilike(search),
                Device.branch_name.ilike(search),
                Device.model_name.ilike(search),
            )
        )

    with sessions() as session:
        devices = session.scalars(
            statement.order_by(Device.created_at.desc(), Device.id)
        ).all()
        return [_device_response(device) for device in devices]


def _require_business_scope(principal: ApiKeyPrincipal) -> None:
    if principal.device_id is not None:
        raise ApiError(
            status_code=403,
            code="BUSINESS_SCOPE_REQUIRED",
            title="Business scope required",
            detail=(
                "Managing devices requires a business-scoped API key "
                "or dashboard session."
            ),
        )


def _clean_required_text(value: str, field: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ApiError(
            status_code=422,
            code="INVALID_DEVICE_REQUEST",
            title="Device request is invalid",
            detail=f"{field} must not be blank.",
            field=field,
        )
    return cleaned


def _clean_optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


@router.post("/devices", status_code=201, response_model=DeviceResponse)
def create_device(
    body: DeviceCreateRequest,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> DeviceResponse:
    _require_business_scope(principal)
    serial_no = _clean_required_text(body.serial_no, "serial_no")
    model_name = _clean_required_text(body.model_name, "model_name")
    model_version = _clean_required_text(body.model_version, "model_version")
    device = Device(
        business_id=principal.business_id,
        environment=body.environment.value,
        zimra_device_id=body.zimra_device_id,
        serial_no=serial_no,
        model_name=model_name,
        model_version=model_version,
        status=DeviceStatus.PENDING.value,
        branch_name=_clean_optional_text(body.branch_name),
        branch_address=body.branch_address,
        branch_contacts=body.branch_contacts,
        operating_mode=_clean_optional_text(body.operating_mode),
        day_max_hrs=body.day_max_hrs,
        day_end_notify_hrs=body.day_end_notify_hrs,
    )
    with sessions() as session:
        session.add(device)
        try:
            session.commit()
        except IntegrityError as error:
            session.rollback()
            raise ApiError(
                status_code=409,
                code="DEVICE_ALREADY_EXISTS",
                title="Device already exists",
                detail=(
                    "A device with this environment and FDMS device ID already exists."
                ),
            ) from error
        session.refresh(device)
        return _device_response(device)


@router.patch("/devices/{device_id}", response_model=DeviceResponse)
def update_device(
    device_id: UUID,
    body: DeviceUpdateRequest,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> DeviceResponse:
    _require_business_scope(principal)
    fields = body.model_fields_set
    with sessions() as session:
        device = session.scalar(
            select(Device).where(
                Device.id == device_id,
                Device.business_id == principal.business_id,
            )
        )
        if device is None:
            raise _device_not_found()

        if "serial_no" in fields:
            if body.serial_no is None:
                raise ApiError(
                    status_code=422,
                    code="INVALID_DEVICE_REQUEST",
                    title="Device request is invalid",
                    detail="serial_no must not be null.",
                    field="serial_no",
                )
            device.serial_no = _clean_required_text(body.serial_no, "serial_no")
        if "model_name" in fields:
            if body.model_name is None:
                raise ApiError(
                    status_code=422,
                    code="INVALID_DEVICE_REQUEST",
                    title="Device request is invalid",
                    detail="model_name must not be null.",
                    field="model_name",
                )
            device.model_name = _clean_required_text(body.model_name, "model_name")
        if "model_version" in fields:
            if body.model_version is None:
                raise ApiError(
                    status_code=422,
                    code="INVALID_DEVICE_REQUEST",
                    title="Device request is invalid",
                    detail="model_version must not be null.",
                    field="model_version",
                )
            device.model_version = _clean_required_text(
                body.model_version, "model_version"
            )
        if "branch_name" in fields:
            device.branch_name = _clean_optional_text(body.branch_name)
        if "branch_address" in fields:
            device.branch_address = body.branch_address
        if "branch_contacts" in fields:
            device.branch_contacts = body.branch_contacts
        if "operating_mode" in fields:
            device.operating_mode = _clean_optional_text(body.operating_mode)
        if "day_max_hrs" in fields:
            device.day_max_hrs = body.day_max_hrs
        if "day_end_notify_hrs" in fields:
            device.day_end_notify_hrs = body.day_end_notify_hrs

        session.commit()
        session.refresh(device)
        return _device_response(device)


@router.get("/devices/{device_id}", response_model=DeviceResponse)
def get_device(
    device_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> DeviceResponse:
    statement = select(Device).where(
        Device.id == device_id,
        Device.business_id == principal.business_id,
    )
    if principal.device_id is not None:
        statement = statement.where(Device.id == principal.device_id)

    with sessions() as session:
        device = session.scalar(statement)
        if device is None:
            raise _device_not_found()
        return _device_response(device)


@router.get(
    "/devices/{device_id}/fiscal-day",
    response_model=FiscalDaySummaryResponse,
)
def get_current_fiscal_day(
    device_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> FiscalDaySummaryResponse:
    device_statement = select(Device).where(
        Device.id == device_id,
        Device.business_id == principal.business_id,
    )
    if principal.device_id is not None:
        device_statement = device_statement.where(Device.id == principal.device_id)

    with sessions() as session:
        device = session.scalar(device_statement)
        if device is None:
            raise _device_not_found()

        fiscal_day = session.scalar(
            select(FiscalDay)
            .where(FiscalDay.device_id == device.id)
            .order_by(FiscalDay.fiscal_day_no.desc())
            .limit(1)
        )
        if fiscal_day is None:
            raise _fiscal_day_not_found()

        return _fiscal_day_summaries(session, [(fiscal_day, device)])[0]


def _scoped_device_for_update(
    session: Session,
    *,
    device_id: UUID,
    principal: ApiKeyPrincipal,
) -> Device:
    statement = select(Device).where(
        Device.id == device_id,
        Device.business_id == principal.business_id,
    )
    if principal.device_id is not None:
        statement = statement.where(Device.id == principal.device_id)
    device = session.scalar(statement.with_for_update())
    if device is None:
        raise _device_not_found()
    return device


@router.post(
    "/devices/{device_id}/fiscal-day/open",
    status_code=201,
    response_model=FiscalDaySummaryResponse,
)
def open_local_fiscal_day(
    device_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> FiscalDaySummaryResponse:
    with sessions.begin() as session:
        device = _scoped_device_for_update(
            session, device_id=device_id, principal=principal
        )
        if device.status in (DeviceStatus.BLOCKED.value, DeviceStatus.ERROR.value):
            raise ApiError(
                status_code=409,
                code="DEVICE_STATE_INVALID",
                title="Device cannot open a fiscal day",
                detail=(
                    f"A device in status '{device.status}' cannot open a fiscal day."
                ),
            )

        existing_open = session.scalar(
            select(FiscalDay)
            .where(
                FiscalDay.device_id == device.id,
                FiscalDay.status != FiscalDayStatus.CLOSED.value,
            )
            .limit(1)
        )
        if existing_open is not None:
            raise ApiError(
                status_code=409,
                code="FISCAL_DAY_ALREADY_OPEN",
                title="Fiscal day is already open",
                detail=(
                    f"Fiscal day {existing_open.fiscal_day_no} is currently "
                    f"'{existing_open.status}' and must be closed first."
                ),
            )

        max_day_no = session.scalar(
            select(func.max(FiscalDay.fiscal_day_no)).where(
                FiscalDay.device_id == device.id
            )
        )
        next_day_no = max(max_day_no or 0, device.current_fiscal_day_no or 0) + 1
        now_local = _harare_now_local()

        fiscal_day = FiscalDay(
            device_id=device.id,
            fiscal_day_no=next_day_no,
            status=FiscalDayStatus.OPENED.value,
            opened_at_local=now_local,
        )
        session.add(fiscal_day)
        device.current_fiscal_day_no = next_day_no
        device.day_open_time_local = now_local.time()
        session.flush()
        return _fiscal_day_summaries(session, [(fiscal_day, device)])[0]


@router.post(
    "/devices/{device_id}/fiscal-day/close",
    response_model=FiscalDaySummaryResponse,
)
def close_local_fiscal_day(
    device_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> FiscalDaySummaryResponse:
    with sessions.begin() as session:
        device = _scoped_device_for_update(
            session, device_id=device_id, principal=principal
        )
        fiscal_day = session.scalar(
            select(FiscalDay)
            .where(
                FiscalDay.device_id == device.id,
                FiscalDay.status != FiscalDayStatus.CLOSED.value,
            )
            .with_for_update()
        )
        if fiscal_day is None:
            raise ApiError(
                status_code=409,
                code="FISCAL_DAY_NOT_OPEN",
                title="No open fiscal day",
                detail="This device has no open fiscal day to close.",
            )
        if fiscal_day.status not in (
            FiscalDayStatus.OPENED.value,
            FiscalDayStatus.CLOSE_FAILED.value,
        ):
            raise ApiError(
                status_code=409,
                code="FISCAL_DAY_TRANSITION_CONFLICT",
                title="Fiscal day cannot be closed",
                detail=(
                    f"Fiscal day {fiscal_day.fiscal_day_no} in status "
                    f"'{fiscal_day.status}' cannot be closed locally."
                ),
            )

        fiscal_day.status = FiscalDayStatus.CLOSED.value
        fiscal_day.closed_at_local = _harare_now_local()
        fiscal_day.closing_error_code = None
        session.flush()
        return _fiscal_day_summaries(session, [(fiscal_day, device)])[0]


@router.get("/fiscal-days", response_model=FiscalDayPageResponse)
def list_fiscal_days(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(min_length=1, max_length=256)] = None,
    device_id: UUID | None = None,
    status: FiscalDayStatus | None = None,
) -> FiscalDayPageResponse:
    effective_device_id = principal.device_id or device_id
    if principal.device_id is not None and (
        device_id is not None and device_id != principal.device_id
    ):
        raise _device_not_found()

    statement = (
        select(FiscalDay, Device)
        .join(Device, FiscalDay.device_id == Device.id)
        .where(Device.business_id == principal.business_id)
    )
    if effective_device_id is not None:
        statement = statement.where(Device.id == effective_device_id)
    if status is not None:
        statement = statement.where(FiscalDay.status == status.value)

    with sessions() as session:
        if effective_device_id is not None:
            device_exists = session.scalar(
                select(Device.id).where(
                    Device.id == effective_device_id,
                    Device.business_id == principal.business_id,
                )
            )
            if device_exists is None:
                raise _device_not_found()
        cursor_values = _parse_cursor(cursor) if cursor is not None else None
        if cursor_values is not None:
            created_at, fiscal_day_id = cursor_values
            statement = statement.where(
                or_(
                    FiscalDay.created_at < created_at,
                    and_(
                        FiscalDay.created_at == created_at,
                        FiscalDay.id < fiscal_day_id,
                    ),
                )
            )
        rows = session.execute(
            statement.order_by(FiscalDay.created_at.desc(), FiscalDay.id.desc()).limit(
                limit + 1
            )
        ).all()

        has_more = len(rows) > limit
        page_rows = rows[:limit]
        summary_rows = [(day, device) for day, device in page_rows]
        return FiscalDayPageResponse(
            items=_fiscal_day_summaries(session, summary_rows),
            next_cursor=(
                _fiscal_day_cursor(page_rows[-1][0]) if has_more and page_rows else None
            ),
        )


@router.get(
    "/devices/{device_id}/fiscal-days",
    response_model=FiscalDayPageResponse,
)
def list_device_fiscal_days(
    device_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(min_length=1, max_length=256)] = None,
    status: FiscalDayStatus | None = None,
) -> FiscalDayPageResponse:
    device_statement = select(Device).where(
        Device.id == device_id,
        Device.business_id == principal.business_id,
    )
    if principal.device_id is not None:
        device_statement = device_statement.where(Device.id == principal.device_id)

    statement = (
        select(FiscalDay, Device)
        .join(Device, FiscalDay.device_id == Device.id)
        .where(
            FiscalDay.device_id == device_id,
            Device.business_id == principal.business_id,
        )
    )
    if principal.device_id is not None:
        statement = statement.where(Device.id == principal.device_id)
    if status is not None:
        statement = statement.where(FiscalDay.status == status.value)

    with sessions() as session:
        device = session.scalar(device_statement)
        if device is None:
            raise _device_not_found()

        cursor_values = _parse_cursor(cursor) if cursor is not None else None
        if cursor_values is not None:
            created_at, fiscal_day_id = cursor_values
            statement = statement.where(
                or_(
                    FiscalDay.created_at < created_at,
                    and_(
                        FiscalDay.created_at == created_at,
                        FiscalDay.id < fiscal_day_id,
                    ),
                )
            )
        rows = session.execute(
            statement.order_by(FiscalDay.created_at.desc(), FiscalDay.id.desc()).limit(
                limit + 1
            )
        ).all()
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        summary_rows = [(day, device) for day, device in page_rows]
        return FiscalDayPageResponse(
            items=_fiscal_day_summaries(session, summary_rows),
            next_cursor=(
                _fiscal_day_cursor(page_rows[-1][0]) if has_more and page_rows else None
            ),
        )


@router.get(
    "/fiscal-days/{fiscal_day_id}/counters",
    response_model=FiscalDayCountersResponse,
)
def get_fiscal_day_counters(
    fiscal_day_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> FiscalDayCountersResponse:
    day_statement = (
        select(FiscalDay)
        .join(Device, FiscalDay.device_id == Device.id)
        .where(
            FiscalDay.id == fiscal_day_id,
            Device.business_id == principal.business_id,
        )
    )
    if principal.device_id is not None:
        day_statement = day_statement.where(Device.id == principal.device_id)

    with sessions() as session:
        fiscal_day = session.scalar(day_statement)
        if fiscal_day is None:
            raise _fiscal_day_not_found()

        counters = session.scalars(
            select(FiscalDayCounter)
            .where(FiscalDayCounter.fiscal_day_id == fiscal_day.id)
            .order_by(
                FiscalDayCounter.counter_type,
                FiscalDayCounter.currency,
                FiscalDayCounter.tax_id,
                FiscalDayCounter.tax_percent,
                FiscalDayCounter.money_type,
            )
        ).all()
        return FiscalDayCountersResponse(
            fiscal_day_id=fiscal_day.id,
            counters_provisional=True,
            items=[
                FiscalDayCounterResponse(
                    counter_type=counter.counter_type,
                    currency=counter.currency,
                    tax_id=counter.tax_id,
                    tax_percent=(
                        format(counter.tax_percent, "f")
                        if counter.tax_percent is not None
                        else None
                    ),
                    money_type=counter.money_type,
                    value=format(counter.value, "f"),
                )
                for counter in counters
            ],
        )


@router.get("/alerts", response_model=AlertPageResponse)
def list_alerts(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(min_length=1, max_length=256)] = None,
    status: AlertStatus | None = None,
    device_id: UUID | None = None,
    alert_type: Annotated[
        str | None,
        Query(min_length=1, max_length=40, alias="type"),
    ] = None,
) -> AlertPageResponse:
    effective_device_id = principal.device_id or device_id
    if principal.device_id is not None and (
        device_id is not None and device_id != principal.device_id
    ):
        raise _device_not_found()

    statement = (
        select(Alert)
        .join(Device, Alert.device_id == Device.id)
        .where(Device.business_id == principal.business_id)
    )
    if effective_device_id is not None:
        statement = statement.where(Device.id == effective_device_id)
    if status is not None:
        statement = statement.where(Alert.status == status.value)
    if alert_type is not None:
        statement = statement.where(Alert.type == alert_type)

    with sessions() as session:
        if effective_device_id is not None:
            device_exists = session.scalar(
                select(Device.id).where(
                    Device.id == effective_device_id,
                    Device.business_id == principal.business_id,
                )
            )
            if device_exists is None:
                raise _device_not_found()

        cursor_values = _parse_cursor(cursor) if cursor is not None else None
        if cursor_values is not None:
            opened_at, alert_id = cursor_values
            statement = statement.where(
                or_(
                    Alert.opened_at < opened_at,
                    and_(
                        Alert.opened_at == opened_at,
                        Alert.id < alert_id,
                    ),
                )
            )
        rows = session.scalars(
            statement.order_by(Alert.opened_at.desc(), Alert.id.desc()).limit(limit + 1)
        ).all()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    return AlertPageResponse(
        items=[_alert_response(alert) for alert in page_rows],
        next_cursor=(_alert_cursor(page_rows[-1]) if has_more and page_rows else None),
    )


def _scoped_alert_statement(
    alert_id: UUID,
    principal: ApiKeyPrincipal,
) -> Select[Alert]:
    statement = (
        select(Alert)
        .join(Device, Alert.device_id == Device.id)
        .where(
            Alert.id == alert_id,
            Device.business_id == principal.business_id,
        )
    )
    if principal.device_id is not None:
        statement = statement.where(Device.id == principal.device_id)
    return statement


@router.post("/alerts/{alert_id}/acknowledge", response_model=AlertResponse)
def acknowledge_alert(
    alert_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> AlertResponse:
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        alert = session.scalar(
            _scoped_alert_statement(alert_id, principal).with_for_update(of=Alert)
        )
        if alert is None:
            raise _alert_not_found()
        transitioned = False
        if alert.status == AlertStatus.OPEN.value:
            alert.status = AlertStatus.ACKNOWLEDGED.value
            alert.acknowledged_at = datetime.now(UTC)
            transitioned = True
        elif alert.status != AlertStatus.ACKNOWLEDGED.value:
            raise _alert_transition_conflict("acknowledged", alert.status)
        if transitioned:
            record_audit_log(
                session,
                actor_type=actor_type,
                actor_id=actor_id,
                action="alert.acknowledged",
                device_id=alert.device_id,
                details={"alert_id": str(alert.id), "type": alert.type},
            )
            device = session.get(Device, alert.device_id)
            if device is not None:
                AlertDeliveryService(sessions).enqueue_alert_webhooks(
                    session,
                    alert=alert,
                    device=device,
                    event="alert.acknowledged",
                )
        session.flush()
        return _alert_response(alert)


@router.post("/alerts/{alert_id}/resolve", response_model=AlertResponse)
def resolve_alert(
    alert_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> AlertResponse:
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        alert = session.scalar(
            _scoped_alert_statement(alert_id, principal).with_for_update(of=Alert)
        )
        if alert is None:
            raise _alert_not_found()
        transitioned = False
        if alert.status == AlertStatus.ACKNOWLEDGED.value:
            alert.status = AlertStatus.RESOLVED.value
            alert.resolved_at = datetime.now(UTC)
            transitioned = True
        elif alert.status != AlertStatus.RESOLVED.value:
            raise _alert_transition_conflict("resolved", alert.status)
        if transitioned:
            record_audit_log(
                session,
                actor_type=actor_type,
                actor_id=actor_id,
                action="alert.resolved",
                device_id=alert.device_id,
                details={"alert_id": str(alert.id), "type": alert.type},
            )
            device = session.get(Device, alert.device_id)
            if device is not None:
                AlertDeliveryService(sessions).enqueue_alert_webhooks(
                    session,
                    alert=alert,
                    device=device,
                    event="alert.resolved",
                )
        session.flush()
        return _alert_response(alert)


@router.get("/alert-contacts", response_model=list[AlertContactResponse])
def list_alert_contacts(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> list[AlertContactResponse]:
    _require_business_scope(principal)
    with sessions() as session:
        contacts = session.scalars(
            select(AlertContact)
            .where(AlertContact.business_id == principal.business_id)
            .order_by(AlertContact.address)
        ).all()
        return [
            AlertContactResponse(
                id=contact.id,
                channel=contact.channel,
                address=contact.address,
                active=contact.active,
            )
            for contact in contacts
        ]


@router.post(
    "/alert-contacts",
    status_code=201,
    response_model=AlertContactResponse,
)
def create_alert_contact(
    body: AlertContactCreateRequest,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> AlertContactResponse:
    _require_business_scope(principal)
    channel = body.channel.strip().lower()
    if channel != "email":
        raise ApiError(
            status_code=422,
            code="INVALID_ALERT_CONTACT",
            title="Alert contact is invalid",
            detail="Only the 'email' alert contact channel is supported.",
            field="channel",
        )
    address = body.address.strip().lower()
    if "@" not in address or "." not in address.partition("@")[2]:
        raise ApiError(
            status_code=422,
            code="INVALID_ALERT_CONTACT",
            title="Alert contact is invalid",
            detail="Enter a valid email address.",
            field="address",
        )
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        contact = AlertContact(
            business_id=principal.business_id,
            channel=channel,
            address=address,
            active=True,
        )
        session.add(contact)
        session.flush()
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="alert_contact.created",
            details={"contact_id": str(contact.id), "channel": channel},
        )
        return AlertContactResponse(
            id=contact.id,
            channel=contact.channel,
            address=contact.address,
            active=contact.active,
        )


@router.delete("/alert-contacts/{contact_id}", status_code=204)
def delete_alert_contact(
    contact_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> Response:
    _require_business_scope(principal)
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        contact = session.scalar(
            select(AlertContact).where(
                AlertContact.id == contact_id,
                AlertContact.business_id == principal.business_id,
            )
        )
        if contact is None:
            raise ApiError(
                status_code=404,
                code="ALERT_CONTACT_NOT_FOUND",
                title="Alert contact not found",
                detail="The alert contact is not available to this business.",
            )
        session.delete(contact)
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="alert_contact.deleted",
            details={"contact_id": str(contact_id)},
        )
    return Response(status_code=204)


@router.get("/webhook-endpoints", response_model=list[WebhookEndpointResponse])
def list_webhook_endpoints(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> list[WebhookEndpointResponse]:
    _require_business_scope(principal)
    with sessions() as session:
        endpoints = session.scalars(
            select(WebhookEndpoint)
            .where(WebhookEndpoint.business_id == principal.business_id)
            .order_by(WebhookEndpoint.url)
        ).all()
        return [
            WebhookEndpointResponse(
                id=endpoint.id,
                url=endpoint.url,
                events=list(endpoint.events),
                active=endpoint.active,
            )
            for endpoint in endpoints
        ]


@router.post(
    "/webhook-endpoints",
    status_code=201,
    response_model=WebhookEndpointCreatedResponse,
)
def create_webhook_endpoint(
    body: WebhookEndpointCreateRequest,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> WebhookEndpointCreatedResponse:
    _require_business_scope(principal)
    url = body.url.strip()
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ApiError(
            status_code=422,
            code="INVALID_WEBHOOK_URL",
            title="Webhook URL is invalid",
            detail="Webhook URL must use http or https with a valid host.",
            field="url",
        )
    events = [event.strip() for event in body.events]
    if not events or any(event not in ALLOWED_WEBHOOK_EVENTS for event in events):
        raise ApiError(
            status_code=422,
            code="INVALID_WEBHOOK_EVENTS",
            title="Webhook events are invalid",
            detail=(
                "Events must be chosen from: "
                + ", ".join(sorted(ALLOWED_WEBHOOK_EVENTS))
            ),
            field="events",
        )

    plaintext_secret, secret_hash = generate_webhook_secret()
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        endpoint = WebhookEndpoint(
            business_id=principal.business_id,
            url=url,
            secret_hash=secret_hash,
            events=list(dict.fromkeys(events)),
            active=True,
        )
        session.add(endpoint)
        session.flush()
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="webhook_endpoint.created",
            details={"endpoint_id": str(endpoint.id), "events": endpoint.events},
        )
        return WebhookEndpointCreatedResponse(
            id=endpoint.id,
            url=endpoint.url,
            events=list(endpoint.events),
            active=endpoint.active,
            secret=plaintext_secret,
        )


@router.delete("/webhook-endpoints/{endpoint_id}", status_code=204)
def delete_webhook_endpoint(
    endpoint_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> Response:
    _require_business_scope(principal)
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        endpoint = session.scalar(
            select(WebhookEndpoint).where(
                WebhookEndpoint.id == endpoint_id,
                WebhookEndpoint.business_id == principal.business_id,
            )
        )
        if endpoint is None:
            raise ApiError(
                status_code=404,
                code="WEBHOOK_ENDPOINT_NOT_FOUND",
                title="Webhook endpoint not found",
                detail="The webhook endpoint is not available to this business.",
            )
        session.delete(endpoint)
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="webhook_endpoint.deleted",
            details={"endpoint_id": str(endpoint_id)},
        )
    return Response(status_code=204)


@router.get("/webhook-deliveries", response_model=list[WebhookDeliveryResponse])
def list_webhook_deliveries(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[WebhookDeliveryResponse]:
    _require_business_scope(principal)
    with sessions() as session:
        deliveries = session.scalars(
            select(WebhookDelivery)
            .join(
                WebhookEndpoint,
                WebhookDelivery.endpoint_id == WebhookEndpoint.id,
            )
            .where(WebhookEndpoint.business_id == principal.business_id)
            .order_by(WebhookDelivery.created_at.desc())
            .limit(limit)
        ).all()
        return [
            WebhookDeliveryResponse(
                id=delivery.id,
                endpoint_id=delivery.endpoint_id,
                event=delivery.event,
                status=delivery.status,
                attempts=delivery.attempts,
                last_response_code=delivery.last_response_code,
                next_attempt_at=_utc_datetime(delivery.next_attempt_at)
                if delivery.next_attempt_at is not None
                else None,
                created_at=_utc_datetime(delivery.created_at),
            )
            for delivery in deliveries
        ]


@router.get("/audit-logs", response_model=list[AuditLogResponse])
def list_audit_logs(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[AuditLogResponse]:
    _require_business_scope(principal)
    with sessions() as session:
        business_device_ids = select(Device.id).where(
            Device.business_id == principal.business_id
        )
        logs = session.scalars(
            select(AuditLog)
            .where(
                or_(
                    AuditLog.device_id.in_(business_device_ids),
                    AuditLog.actor_id == str(principal.business_id),
                )
            )
            .order_by(AuditLog.at.desc())
            .limit(limit)
        ).all()
        return [
            AuditLogResponse(
                id=entry.id,
                at=_utc_datetime(entry.at),
                actor_type=entry.actor_type,
                actor_id=entry.actor_id,
                action=entry.action,
                device_id=entry.device_id,
                details=entry.details,
            )
            for entry in logs
        ]


@router.get("/receipts", response_model=ReceiptPageResponse)
def list_receipts(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[str | None, Query(min_length=1, max_length=256)] = None,
    device_id: UUID | None = None,
    fiscal_day_no: Annotated[int | None, Query(ge=1)] = None,
    status: ReceiptStatus | None = None,
    validation_color: ValidationColor | None = None,
    invoice_no: Annotated[str | None, Query(min_length=1, max_length=50)] = None,
    q: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
) -> ReceiptPageResponse:
    effective_device_id = principal.device_id or device_id
    if principal.device_id is not None and (
        device_id is not None and device_id != principal.device_id
    ):
        raise _device_not_found()

    cursor_values = _parse_cursor(cursor) if cursor is not None else None
    statement = (
        select(Receipt, FiscalDay.fiscal_day_no)
        .join(FiscalDay, Receipt.fiscal_day_id == FiscalDay.id)
        .where(Receipt.business_id == principal.business_id)
    )
    if effective_device_id is not None:
        statement = statement.where(Receipt.device_id == effective_device_id)
    if fiscal_day_no is not None:
        statement = statement.where(FiscalDay.fiscal_day_no == fiscal_day_no)
    if status is not None:
        statement = statement.where(Receipt.status == status.value)
    if validation_color is not None:
        statement = statement.where(Receipt.validation_color == validation_color.value)
    if invoice_no is not None:
        statement = statement.where(Receipt.invoice_no == invoice_no)
    if q is not None:
        statement = statement.where(Receipt.invoice_no.ilike(f"%{q}%"))
    if cursor_values is not None:
        created_at, receipt_id = cursor_values
        statement = statement.where(
            or_(
                Receipt.created_at < created_at,
                and_(
                    Receipt.created_at == created_at,
                    Receipt.id < receipt_id,
                ),
            )
        )

    with sessions() as session:
        if effective_device_id is not None:
            device_exists = session.scalar(
                select(Device.id).where(
                    Device.id == effective_device_id,
                    Device.business_id == principal.business_id,
                )
            )
            if device_exists is None:
                raise _device_not_found()
        rows = session.execute(
            statement.order_by(Receipt.created_at.desc(), Receipt.id.desc()).limit(
                limit + 1
            )
        ).all()

    has_more = len(rows) > limit
    page_rows = rows[:limit]
    return ReceiptPageResponse(
        items=[_receipt_summary(receipt, day_no) for receipt, day_no in page_rows],
        next_cursor=(
            _receipt_cursor(page_rows[-1][0]) if has_more and page_rows else None
        ),
    )


@router.get("/receipts/{receipt_id}", response_model=ReceiptDetailResponse)
def get_receipt(
    receipt_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> ReceiptDetailResponse:
    statement = (
        select(Receipt, FiscalDay.fiscal_day_no)
        .join(FiscalDay, Receipt.fiscal_day_id == FiscalDay.id)
        .where(
            Receipt.id == receipt_id,
            Receipt.business_id == principal.business_id,
        )
    )
    if principal.device_id is not None:
        statement = statement.where(Receipt.device_id == principal.device_id)

    with sessions() as session:
        row = session.execute(statement).first()
        if row is None:
            raise ApiError(
                status_code=404,
                code="RECEIPT_NOT_FOUND",
                title="Receipt not found",
                detail="The receipt is not available to this API key.",
            )
        receipt, fiscal_day_no = row
        return _receipt_detail(session, receipt, fiscal_day_no)


@router.post(
    "/devices/{device_id}/receipts",
    status_code=202,
    response_model=ReceiptDetailResponse,
)
def create_receipt(
    device_id: UUID,
    body: ReceiptCreateRequest,
    response: Response,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> ReceiptDetailResponse:
    if principal.device_id is not None and principal.device_id != device_id:
        raise _device_not_found()

    receipt_date_local = _receipt_date(body.receipt_date_local)
    with sessions() as session:
        device = session.scalar(
            select(Device).where(
                Device.id == device_id,
                Device.business_id == principal.business_id,
            )
        )
        business = session.get(Business, principal.business_id)
        if device is None:
            raise _device_not_found()
        if business is None:
            raise ApiError(
                status_code=404,
                code="BUSINESS_NOT_FOUND",
                title="Business not found",
                detail="The business is not available to this API key.",
            )
        draft = _receipt_draft(
            body,
            business=business,
            device_id=device_id,
            session=session,
            receipt_date_local=receipt_date_local,
        )

    service = ReceiptSubmissionService(sessions)
    try:
        result, _ = service.submit(
            business_id=principal.business_id,
            device_id=device_id,
            draft=draft,
            receipt_date_local=receipt_date_local,
            receipt_date_is_implicit=body.receipt_date_local is None,
        )
    except ReceiptValidationError as error:
        issue = error.issues[0]
        raise ApiError(
            status_code=422,
            code=issue.code,
            title="Receipt is invalid",
            detail=issue.detail,
            field=issue.field,
        ) from error
    except ReceiptConflictError as error:
        raise ApiError(
            status_code=409,
            code="INVOICE_NUMBER_CONFLICT",
            title="Invoice number conflict",
            detail="This invoice number was already used with different receipt data.",
            field="invoice_no",
        ) from error
    except ReceiptStateError as error:
        raise ApiError(
            status_code=409,
            code="RECEIPT_STATE_CONFLICT",
            title="Receipt cannot be queued",
            detail=str(error),
        ) from error

    with sessions() as session:
        row = session.execute(
            select(Receipt, FiscalDay.fiscal_day_no)
            .join(FiscalDay, Receipt.fiscal_day_id == FiscalDay.id)
            .where(
                Receipt.id == result.id,
                Receipt.business_id == principal.business_id,
            )
        ).first()
        if row is None:
            raise ApiError(
                status_code=500,
                code="RECEIPT_READBACK_FAILED",
                title="Receipt could not be returned",
                detail="The queued receipt could not be loaded.",
            )
        receipt, fiscal_day_no = row
        response.status_code = (
            202 if result.status in {"queued", "signed", "submitting"} else 200
        )
        return _receipt_detail(session, receipt, fiscal_day_no)


def _tax_certificate_response(
    cert: TaxClearanceCertificate, *, today: date
) -> TaxClearanceCertificateResponse:
    return TaxClearanceCertificateResponse(
        id=cert.id,
        certificate_number=cert.certificate_number,
        tax_year=cert.tax_year,
        issued_date=cert.issued_date,
        expiry_date=cert.expiry_date,
        verification_code=cert.verification_code,
        status=cert.status,
        effective_status=effective_certificate_status(cert, today=today),
        days_until_expiry=days_until_expiry(cert, today=today),
        notes=cert.notes,
        has_document=cert.document_bytes is not None,
        document_filename=cert.document_filename,
        created_at=_utc_datetime(cert.created_at),
    )


def _compliance_obligation_response(
    obligation: ComplianceObligation, *, today: date
) -> ComplianceObligationResponse:
    return ComplianceObligationResponse(
        id=obligation.id,
        obligation_type=obligation.obligation_type,
        title=obligation.title,
        period_label=obligation.period_label,
        due_date=obligation.due_date,
        status=obligation.status,
        effective_status=effective_obligation_status(obligation, today=today),
        completed_at=(
            _utc_datetime(obligation.completed_at)
            if obligation.completed_at is not None
            else None
        ),
        notes=obligation.notes,
        created_at=_utc_datetime(obligation.created_at),
    )


@router.get("/tax-clearance", response_model=TaxClearanceOverviewResponse)
def get_tax_clearance_overview(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> TaxClearanceOverviewResponse:
    _require_business_scope(principal)
    today = _harare_now_local().date()
    with sessions() as session:
        certs = list(
            session.scalars(
                select(TaxClearanceCertificate)
                .where(TaxClearanceCertificate.business_id == principal.business_id)
                .order_by(
                    TaxClearanceCertificate.expiry_date.desc(),
                    TaxClearanceCertificate.created_at.desc(),
                )
            ).all()
        )
        obligations = list(
            session.scalars(
                select(ComplianceObligation)
                .where(ComplianceObligation.business_id == principal.business_id)
                .order_by(
                    ComplianceObligation.due_date.asc(),
                    ComplianceObligation.created_at.desc(),
                )
            ).all()
        )
    warnings = compute_tax_clearance_warnings(certs, obligations, today=today)
    return TaxClearanceOverviewResponse(
        as_of=today,
        certificates=[_tax_certificate_response(c, today=today) for c in certs],
        obligations=[
            _compliance_obligation_response(o, today=today) for o in obligations
        ],
        warnings=[
            TaxClearanceWarningResponse(
                code=w.code,
                severity=w.severity,
                title=w.title,
                detail=w.detail,
            )
            for w in warnings
        ],
    )


@router.post(
    "/tax-clearance/certificates",
    status_code=201,
    response_model=TaxClearanceCertificateResponse,
)
def create_tax_clearance_certificate(
    body: TaxClearanceCertificateCreateRequest,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> TaxClearanceCertificateResponse:
    _require_business_scope(principal)
    cert_no = _clean_required_text(body.certificate_number, "certificate_number")
    if body.expiry_date < body.issued_date:
        raise ApiError(
            status_code=422,
            code="INVALID_TAX_CLEARANCE_DATES",
            title="Certificate dates are invalid",
            detail="expiry_date must be on or after issued_date.",
            field="expiry_date",
        )
    today = _harare_now_local().date()
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        cert = TaxClearanceCertificate(
            business_id=principal.business_id,
            certificate_number=cert_no,
            tax_year=body.tax_year,
            issued_date=body.issued_date,
            expiry_date=body.expiry_date,
            verification_code=_clean_optional_text(body.verification_code),
            status="active",
            notes=_clean_optional_text(body.notes),
        )
        session.add(cert)
        session.flush()
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="tax_clearance.certificate_created",
            details={
                "certificate_id": str(cert.id),
                "certificate_number": cert.certificate_number,
                "expiry_date": cert.expiry_date.isoformat(),
            },
        )
        return _tax_certificate_response(cert, today=today)


@router.post(
    "/tax-clearance/certificates/{certificate_id}/revoke",
    response_model=TaxClearanceCertificateResponse,
)
def revoke_tax_clearance_certificate(
    certificate_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> TaxClearanceCertificateResponse:
    _require_business_scope(principal)
    today = _harare_now_local().date()
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        cert = session.scalar(
            select(TaxClearanceCertificate).where(
                TaxClearanceCertificate.id == certificate_id,
                TaxClearanceCertificate.business_id == principal.business_id,
            )
        )
        if cert is None:
            raise ApiError(
                status_code=404,
                code="TAX_CERTIFICATE_NOT_FOUND",
                title="Tax clearance certificate not found",
                detail=(
                    "The tax clearance certificate is not available to this business."
                ),
            )
        if cert.status != "revoked":
            cert.status = "revoked"
            record_audit_log(
                session,
                actor_type=actor_type,
                actor_id=actor_id,
                action="tax_clearance.certificate_revoked",
                details={"certificate_id": str(cert.id)},
            )
        session.flush()
        return _tax_certificate_response(cert, today=today)


@router.delete("/tax-clearance/certificates/{certificate_id}", status_code=204)
def delete_tax_clearance_certificate(
    certificate_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> Response:
    _require_business_scope(principal)
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        cert = session.scalar(
            select(TaxClearanceCertificate).where(
                TaxClearanceCertificate.id == certificate_id,
                TaxClearanceCertificate.business_id == principal.business_id,
            )
        )
        if cert is None:
            raise ApiError(
                status_code=404,
                code="TAX_CERTIFICATE_NOT_FOUND",
                title="Tax clearance certificate not found",
                detail=(
                    "The tax clearance certificate is not available to this business."
                ),
            )
        session.delete(cert)
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="tax_clearance.certificate_deleted",
            details={"certificate_id": str(certificate_id)},
        )
    return Response(status_code=204)


@router.post(
    "/tax-clearance/obligations",
    status_code=201,
    response_model=ComplianceObligationResponse,
)
def create_compliance_obligation(
    body: ComplianceObligationCreateRequest,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> ComplianceObligationResponse:
    _require_business_scope(principal)
    ob_type = body.obligation_type.strip().upper()
    if ob_type not in ALLOWED_OBLIGATION_TYPES:
        raise ApiError(
            status_code=422,
            code="INVALID_OBLIGATION_TYPE",
            title="Obligation type is invalid",
            detail=(
                "obligation_type must be one of: "
                + ", ".join(sorted(ALLOWED_OBLIGATION_TYPES))
            ),
            field="obligation_type",
        )
    title = _clean_required_text(body.title, "title")
    period_label = _clean_required_text(body.period_label, "period_label")
    today = _harare_now_local().date()
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        obligation = ComplianceObligation(
            business_id=principal.business_id,
            obligation_type=ob_type,
            title=title,
            period_label=period_label,
            due_date=body.due_date,
            status="pending",
            notes=_clean_optional_text(body.notes),
        )
        session.add(obligation)
        session.flush()
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="tax_clearance.obligation_created",
            details={
                "obligation_id": str(obligation.id),
                "obligation_type": ob_type,
                "due_date": obligation.due_date.isoformat(),
            },
        )
        return _compliance_obligation_response(obligation, today=today)


@router.post(
    "/tax-clearance/obligations/{obligation_id}/complete",
    response_model=ComplianceObligationResponse,
)
def complete_compliance_obligation(
    obligation_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> ComplianceObligationResponse:
    _require_business_scope(principal)
    today = _harare_now_local().date()
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        obligation = session.scalar(
            select(ComplianceObligation).where(
                ComplianceObligation.id == obligation_id,
                ComplianceObligation.business_id == principal.business_id,
            )
        )
        if obligation is None:
            raise ApiError(
                status_code=404,
                code="OBLIGATION_NOT_FOUND",
                title="Compliance obligation not found",
                detail="The compliance obligation is not available to this business.",
            )
        if obligation.status != "completed":
            obligation.status = "completed"
            obligation.completed_at = datetime.now(UTC)
            record_audit_log(
                session,
                actor_type=actor_type,
                actor_id=actor_id,
                action="tax_clearance.obligation_completed",
                details={"obligation_id": str(obligation.id)},
            )
        session.flush()
        return _compliance_obligation_response(obligation, today=today)


@router.delete("/tax-clearance/obligations/{obligation_id}", status_code=204)
def delete_compliance_obligation(
    obligation_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> Response:
    _require_business_scope(principal)
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        obligation = session.scalar(
            select(ComplianceObligation).where(
                ComplianceObligation.id == obligation_id,
                ComplianceObligation.business_id == principal.business_id,
            )
        )
        if obligation is None:
            raise ApiError(
                status_code=404,
                code="OBLIGATION_NOT_FOUND",
                title="Compliance obligation not found",
                detail="The compliance obligation is not available to this business.",
            )
        session.delete(obligation)
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="tax_clearance.obligation_deleted",
            details={"obligation_id": str(obligation_id)},
        )
    return Response(status_code=204)


_MAX_CERT_PDF_BYTES = 2 * 1024 * 1024


@router.post(
    "/tax-clearance/certificates/{certificate_id}/document",
    response_model=TaxClearanceCertificateResponse,
)
async def upload_tax_clearance_document(
    certificate_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    file: Annotated[UploadFile, File(...)],
) -> TaxClearanceCertificateResponse:
    _require_business_scope(principal)
    raw = await file.read(_MAX_CERT_PDF_BYTES + 1)
    if len(raw) == 0 or len(raw) > _MAX_CERT_PDF_BYTES:
        raise ApiError(
            status_code=422,
            code="INVALID_CERTIFICATE_DOCUMENT",
            title="Document is invalid",
            detail="Upload a non-empty PDF file up to 2 MB.",
        )
    if not raw.startswith(b"%PDF-"):
        raise ApiError(
            status_code=422,
            code="INVALID_CERTIFICATE_DOCUMENT",
            title="Document must be a PDF",
            detail="Only PDF files are supported for ITF263 certificates.",
        )
    filename = (file.filename or "itf263.pdf").strip()[:255] or "itf263.pdf"
    if not filename.lower().endswith(".pdf"):
        filename = f"{filename[:251]}.pdf"

    today = _harare_now_local().date()
    actor_type = "api_key" if principal.api_key_id is not None else "dashboard_user"
    actor_id = str(principal.api_key_id or principal.business_id)
    with sessions.begin() as session:
        cert = session.scalar(
            select(TaxClearanceCertificate).where(
                TaxClearanceCertificate.id == certificate_id,
                TaxClearanceCertificate.business_id == principal.business_id,
            )
        )
        if cert is None:
            raise ApiError(
                status_code=404,
                code="TAX_CERTIFICATE_NOT_FOUND",
                title="Tax clearance certificate not found",
                detail=(
                    "The tax clearance certificate is not available to this business."
                ),
            )
        cert.document_filename = filename
        cert.document_content_type = "application/pdf"
        cert.document_bytes = raw
        record_audit_log(
            session,
            actor_type=actor_type,
            actor_id=actor_id,
            action="tax_clearance.document_uploaded",
            details={
                "certificate_id": str(cert.id),
                "filename": filename,
                "size_bytes": len(raw),
            },
        )
        session.flush()
        return _tax_certificate_response(cert, today=today)


@router.get("/tax-clearance/certificates/{certificate_id}/document")
def download_tax_clearance_document(
    certificate_id: UUID,
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
) -> Response:
    _require_business_scope(principal)
    with sessions() as session:
        cert = session.scalar(
            select(TaxClearanceCertificate).where(
                TaxClearanceCertificate.id == certificate_id,
                TaxClearanceCertificate.business_id == principal.business_id,
            )
        )
        if cert is None or cert.document_bytes is None:
            raise ApiError(
                status_code=404,
                code="TAX_CERTIFICATE_DOCUMENT_NOT_FOUND",
                title="Certificate document not found",
                detail="No PDF document is attached to this certificate.",
            )
        safe_name = (cert.document_filename or "itf263.pdf").replace('"', "")
        return Response(
            content=cert.document_bytes,
            media_type=cert.document_content_type or "application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_name}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
            },
        )


@dataclass
class _CurrencyBucket:
    receipt_count: int = 0
    queued_count: int = 0
    accepted_count: int = 0
    gross_sales: Decimal = Decimal("0.00")


@router.get(
    "/tax-clearance/period-summary",
    response_model=TaxClearancePeriodSummaryResponse,
)
def get_tax_clearance_period_summary(
    principal: Annotated[ApiKeyPrincipal, Depends(require_business_api_key)],
    sessions: Annotated[sessionmaker[Session], Depends(_session_factory)],
    from_date: date | None = None,
    to_date: date | None = None,
) -> TaxClearancePeriodSummaryResponse:
    _require_business_scope(principal)
    today = _harare_now_local().date()
    end_date = to_date or today
    start_date = from_date or end_date.replace(day=1)
    if end_date < start_date:
        raise ApiError(
            status_code=422,
            code="INVALID_DATE_RANGE",
            title="Date range is invalid",
            detail="to_date must be on or after from_date.",
            field="to_date",
        )

    start_dt = datetime.combine(start_date, datetime.min.time())
    end_dt = datetime.combine(end_date, datetime.max.time())

    with sessions() as session:
        receipts = session.scalars(
            select(Receipt).where(
                Receipt.business_id == principal.business_id,
                Receipt.receipt_date_local >= start_dt,
                Receipt.receipt_date_local <= end_dt,
                Receipt.status != "failed",
            )
        ).all()

        currency_buckets: dict[str, _CurrencyBucket] = {}
        receipt_ids: list[UUID] = []
        receipt_currency: dict[UUID, str] = {}
        for rec in receipts:
            receipt_ids.append(rec.id)
            receipt_currency[rec.id] = rec.currency
            bucket = currency_buckets.setdefault(rec.currency, _CurrencyBucket())
            bucket.receipt_count += 1
            if rec.status == "queued":
                bucket.queued_count += 1
            if rec.status == "accepted":
                bucket.accepted_count += 1
            bucket.gross_sales += rec.receipt_total

        tax_buckets: dict[
            tuple[str, str | None, Decimal | None], dict[str, Decimal]
        ] = {}
        if receipt_ids:
            taxes = session.scalars(
                select(ReceiptTax).where(ReceiptTax.receipt_id.in_(receipt_ids))
            ).all()
            for tax in taxes:
                cur = receipt_currency[tax.receipt_id]
                key = (cur, tax.tax_code, tax.tax_percent)
                tb = tax_buckets.setdefault(
                    key,
                    {
                        "tax_amount": Decimal("0.00"),
                        "sales_amount_with_tax": Decimal("0.00"),
                    },
                )
                tb["tax_amount"] += tax.tax_amount
                tb["sales_amount_with_tax"] += tax.sales_amount_with_tax

    return TaxClearancePeriodSummaryResponse(
        from_date=start_date,
        to_date=end_date,
        provisional=True,
        zimra_verified=False,
        currencies=[
            TaxPeriodCurrencySummaryResponse(
                currency=cur,
                receipt_count=data.receipt_count,
                queued_count=data.queued_count,
                accepted_count=data.accepted_count,
                gross_sales=format(data.gross_sales, ".2f"),
            )
            for cur, data in sorted(currency_buckets.items())
        ],
        tax_breakdown=[
            TaxPeriodBreakdownResponse(
                currency=cur,
                tax_code=code,
                tax_percent=format(pct, "f") if pct is not None else None,
                tax_amount=format(vals["tax_amount"], ".2f"),
                sales_amount_with_tax=format(vals["sales_amount_with_tax"], ".2f"),
            )
            for (cur, code, pct), vals in sorted(
                tax_buckets.items(),
                key=lambda item: (item[0][0], item[0][1] or ""),
            )
        ],
    )

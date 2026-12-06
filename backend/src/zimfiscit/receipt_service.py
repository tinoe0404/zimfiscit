from __future__ import annotations

import calendar
import hashlib
import json
from dataclasses import dataclass, fields, is_dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.models import (
    Device,
    DeviceTax,
    FiscalDay,
    FiscalDayCounter,
    Receipt,
)
from zimfiscit.models import (
    ReceiptLine as ReceiptLineRecord,
)
from zimfiscit.models import (
    ReceiptPayment as ReceiptPaymentRecord,
)
from zimfiscit.models import (
    ReceiptTax as ReceiptTaxRecord,
)
from zimfiscit.validation import (
    ReceiptDraft,
    ReceiptLine,
    ReceiptTax,
    ValidationIssue,
    validate_receipt,
)


class ReceiptSubmissionError(Exception):
    pass


class ReceiptValidationError(ReceiptSubmissionError):
    def __init__(self, issues: tuple[ValidationIssue, ...]) -> None:
        self.issues = issues
        super().__init__("Receipt validation failed.")


class ReceiptConflictError(ReceiptSubmissionError):
    pass


class ReceiptStateError(ReceiptSubmissionError):
    pass


@dataclass(frozen=True)
class ReceiptSubmissionResult:
    id: UUID
    receipt_global_no: int
    receipt_counter: int
    status: str


def _json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Receipt values must be finite.")
        return format(value, "f")
    if isinstance(value, StrEnum):
        return value.value
    if isinstance(value, datetime):
        return value.isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: _json_value(getattr(value, field.name))
            for field in fields(value)
        }
    if isinstance(value, dict):
        if not all(isinstance(key, str) for key in value):
            raise TypeError("Receipt object keys must be strings.")
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    if isinstance(value, float):
        raise TypeError("Receipt values must not use binary floating-point.")
    if value is None or isinstance(value, (str, int, bool)):
        return value
    raise TypeError(f"Unsupported receipt value: {type(value).__name__}.")


def canonical_receipt_payload(
    draft: ReceiptDraft,
    receipt_date_local: datetime,
    *,
    include_receipt_date_in_hash: bool = True,
) -> tuple[dict[str, Any], bytes]:
    payload = _json_value(draft)
    if not isinstance(payload, dict):
        raise TypeError("Receipt payload must serialize to an object.")
    payload["receipt_date_local"] = receipt_date_local.isoformat()
    hash_payload = (
        payload
        if include_receipt_date_in_hash
        else {
            key: value for key, value in payload.items() if key != "receipt_date_local"
        }
    )
    encoded = json.dumps(
        hash_payload,
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return payload, encoded


class ReceiptSubmissionService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def submit(
        self,
        *,
        business_id: UUID,
        device_id: UUID,
        draft: ReceiptDraft,
        receipt_date_local: datetime,
        receipt_date_is_implicit: bool = False,
    ) -> tuple[ReceiptSubmissionResult, bool]:
        taxes_provided = bool(draft.taxes)
        payload: dict[str, Any] = {}
        request_hash = b""

        if taxes_provided:
            issues = validate_receipt(draft)
            if issues:
                raise ReceiptValidationError(issues)

            payload, canonical = canonical_receipt_payload(
                draft,
                receipt_date_local,
                include_receipt_date_in_hash=not receipt_date_is_implicit,
            )
            request_hash = hashlib.sha256(canonical).digest()

        try:
            with self._sessions.begin() as session:
                if taxes_provided:
                    existing = session.scalar(
                        select(Receipt).where(
                            Receipt.business_id == business_id,
                            Receipt.invoice_no == draft.invoice_no,
                        )
                    )
                    if existing is not None:
                        return self._existing(existing, request_hash), False

                device = session.scalar(
                    select(Device)
                    .where(
                        Device.id == device_id,
                        Device.business_id == business_id,
                    )
                    .with_for_update()
                )
                if device is None:
                    raise ReceiptStateError("Device is not available to this business.")
                if device.status != "active":
                    raise ReceiptStateError("Device is not active.")

                if not taxes_provided:
                    draft = self._derive_missing_taxes(
                        session,
                        device_id=device.id,
                        draft=draft,
                        receipt_date_local=receipt_date_local,
                    )
                    issues = validate_receipt(draft)
                    if issues:
                        raise ReceiptValidationError(issues)
                    payload, canonical = canonical_receipt_payload(
                        draft,
                        receipt_date_local,
                        include_receipt_date_in_hash=not receipt_date_is_implicit,
                    )
                    request_hash = hashlib.sha256(canonical).digest()
                    existing = session.scalar(
                        select(Receipt).where(
                            Receipt.business_id == business_id,
                            Receipt.invoice_no == draft.invoice_no,
                        )
                    )
                    if existing is not None:
                        return self._existing(existing, request_hash), False

                self._validate_tax_configuration(
                    session, device.id, draft, receipt_date_local
                )
                original_receipt = self._validate_credit_debit_reference(
                    session, business_id, draft, receipt_date_local
                )

                fiscal_day = session.scalar(
                    select(FiscalDay)
                    .where(
                        FiscalDay.device_id == device.id,
                        FiscalDay.status == "Opened",
                    )
                    .with_for_update()
                )
                if fiscal_day is None:
                    raise ReceiptStateError("Device has no open fiscal day.")

                global_no = device.last_receipt_global_no + 1
                day_counter = fiscal_day.last_receipt_counter + 1
                receipt = Receipt(
                    business_id=business_id,
                    device_id=device.id,
                    fiscal_day_id=fiscal_day.id,
                    original_receipt_id=(
                        original_receipt.id if original_receipt is not None else None
                    ),
                    receipt_global_no=global_no,
                    receipt_counter=day_counter,
                    invoice_no=draft.invoice_no,
                    receipt_type=draft.receipt_type.value,
                    currency=draft.currency,
                    receipt_total=draft.total,
                    request_hash=request_hash,
                    request_payload=payload,
                    receipt_date_local=receipt_date_local,
                    lines_tax_inclusive=draft.prices_include_tax,
                    print_form=draft.print_form,
                    receipt_notes=draft.notes,
                    buyer=(
                        {
                            "register_name": draft.buyer.register_name,
                            "trade_name": draft.buyer.trade_name,
                            "tin": draft.buyer.tin,
                            "vat_number": draft.buyer.vat_number,
                            "address": draft.buyer.address,
                            "contacts": draft.buyer.contacts,
                        }
                        if draft.buyer is not None
                        else None
                    ),
                    credit_debit_ref=(
                        {"reference": draft.credit_debit_ref}
                        if draft.credit_debit_ref is not None
                        else None
                    ),
                    status="queued",
                )
                device.last_receipt_global_no = global_no
                fiscal_day.last_receipt_counter = day_counter
                device.last_receipt_counter = day_counter
                session.add(receipt)
                session.flush()
                for line_no, line in enumerate(draft.lines, start=1):
                    if (
                        line.line_type is None
                        or line.name is None
                        or line.quantity is None
                        or line.tax_id is None
                    ):
                        raise ReceiptStateError(
                            "Validated receipt line is missing required fields."
                        )
                    session.add(
                        ReceiptLineRecord(
                            receipt_id=receipt.id,
                            line_no=line_no,
                            line_type=line.line_type,
                            hs_code=line.hs_code,
                            name=line.name,
                            price=line.price,
                            quantity=line.quantity,
                            line_total=line.total,
                            tax_code=line.tax_code,
                            tax_percent=line.tax_percent,
                            tax_id=line.tax_id,
                        )
                    )
                for tax in draft.taxes:
                    if tax.tax_id is None:
                        raise ReceiptStateError(
                            "Validated receipt tax is missing its tax ID."
                        )
                    session.add(
                        ReceiptTaxRecord(
                            receipt_id=receipt.id,
                            tax_id=tax.tax_id,
                            tax_code=tax.tax_code,
                            tax_percent=tax.tax_percent,
                            tax_amount=tax.tax_amount,
                            sales_amount_with_tax=tax.sales_amount_with_tax,
                        )
                    )
                for payment in draft.payments:
                    if payment.money_type is None:
                        raise ReceiptStateError(
                            "Validated receipt payment is missing its money type."
                        )
                    session.add(
                        ReceiptPaymentRecord(
                            receipt_id=receipt.id,
                            money_type=payment.money_type,
                            payment_amount=payment.amount,
                        )
                    )
                self._apply_fiscal_counters(session, fiscal_day, draft)
                session.flush()
                result = ReceiptSubmissionResult(
                    id=receipt.id,
                    receipt_global_no=receipt.receipt_global_no,
                    receipt_counter=receipt.receipt_counter,
                    status=receipt.status,
                )
                return result, True
        except IntegrityError:
            with self._sessions() as session:
                existing = session.scalar(
                    select(Receipt).where(
                        Receipt.business_id == business_id,
                        Receipt.invoice_no == draft.invoice_no,
                    )
                )
                if existing is None:
                    raise
                return self._existing(existing, request_hash), False

    @staticmethod
    def _existing(receipt: Receipt, request_hash: bytes) -> ReceiptSubmissionResult:
        if receipt.request_hash != request_hash:
            raise ReceiptConflictError(
                "Invoice number was already used with a different receipt body."
            )
        return ReceiptSubmissionResult(
            id=receipt.id,
            receipt_global_no=receipt.receipt_global_no,
            receipt_counter=receipt.receipt_counter,
            status=receipt.status,
        )

    @staticmethod
    def _derive_missing_taxes(
        session: Session,
        *,
        device_id: UUID,
        draft: ReceiptDraft,
        receipt_date_local: datetime,
    ) -> ReceiptDraft:
        if draft.taxes:
            return draft
        if not draft.lines:
            return draft
        if not draft.prices_include_tax:
            raise ReceiptValidationError(
                (
                    ValidationIssue(
                        "TAX_CALCULATION_REQUIRED",
                        "taxes",
                        "Tax summaries are required when prices do not include tax.",
                    ),
                )
            )

        derived_lines: list[ReceiptLine] = []
        groups: dict[tuple[int, str | None, Decimal | None], Decimal] = {}
        for index, line in enumerate(draft.lines):
            if line.tax_id is None:
                raise ReceiptValidationError(
                    (
                        ValidationIssue(
                            "INVALID_TAX_ID",
                            f"lines[{index}].tax_id",
                            "A non-negative tax ID is required for every line.",
                        ),
                    )
                )
            configured_tax = session.scalar(
                select(DeviceTax)
                .where(
                    DeviceTax.device_id == device_id,
                    DeviceTax.tax_id == line.tax_id,
                    DeviceTax.valid_from <= receipt_date_local.date(),
                    (DeviceTax.valid_till.is_(None))
                    | (DeviceTax.valid_till >= receipt_date_local.date()),
                )
                .order_by(DeviceTax.valid_from.desc())
                .limit(1)
            )
            if configured_tax is None:
                raise ReceiptValidationError(
                    (
                        ValidationIssue(
                            "TAX_CONFIGURATION_MISMATCH",
                            f"lines[{index}].tax_id",
                            "Tax ID must match device configuration for receipt date.",
                        ),
                    )
                )

            resolved_percent = configured_tax.tax_percent
            resolved_code = configured_tax.tax_code
            if line.tax_percent is not None and line.tax_percent != resolved_percent:
                raise ReceiptValidationError(
                    (
                        ValidationIssue(
                            "TAX_CONFIGURATION_MISMATCH",
                            f"lines[{index}].tax_percent",
                            "Line tax percent must match device configuration.",
                        ),
                    )
                )
            if line.tax_code is not None and line.tax_code != resolved_code:
                raise ReceiptValidationError(
                    (
                        ValidationIssue(
                            "TAX_CONFIGURATION_MISMATCH",
                            f"lines[{index}].tax_code",
                            "Line tax code must match device configuration.",
                        ),
                    )
                )
            if resolved_percent not in (None, Decimal("0"), Decimal("0.00")):
                raise ReceiptValidationError(
                    (
                        ValidationIssue(
                            "TAX_CALCULATION_REQUIRED",
                            "taxes",
                            "Tax summaries are required for non-zero tax rates until "
                            "verified ZIMRA tax calculation is available.",
                        ),
                    )
                )

            normalized_line = replace(
                line,
                tax_code=resolved_code,
                tax_percent=resolved_percent,
            )
            derived_lines.append(normalized_line)
            key = (line.tax_id, resolved_code, resolved_percent)
            groups[key] = groups.get(key, Decimal("0.00")) + line.total

        taxes = tuple(
            ReceiptTax(
                sales_amount_with_tax=amount,
                tax_amount=Decimal("0.00"),
                tax_id=tax_id,
                tax_code=tax_code,
                tax_percent=tax_percent,
            )
            for (tax_id, tax_code, tax_percent), amount in groups.items()
        )
        return replace(draft, lines=tuple(derived_lines), taxes=taxes)

    @staticmethod
    def _apply_fiscal_counters(
        session: Session, fiscal_day: FiscalDay, draft: ReceiptDraft
    ) -> None:
        if draft.receipt_type.value == "FiscalInvoice":
            counter_types = ("SaleByTax", "SaleTaxByTax")
        elif draft.receipt_type.value == "CreditNote":
            counter_types = ("CreditNoteByTax", "CreditNoteTaxByTax")
        else:
            counter_types = ("DebitNoteByTax", "DebitNoteTaxByTax")

        deltas: dict[tuple[str, int, Decimal | None, str | None], Decimal] = {}
        for tax in draft.taxes:
            if tax.tax_id is None:
                raise ReceiptStateError("Validated receipt tax is missing its tax ID.")
            for counter_type, value in zip(
                counter_types,
                (tax.sales_amount_with_tax, tax.tax_amount),
                strict=True,
            ):
                tax_key = (counter_type, tax.tax_id, tax.tax_percent, None)
                deltas[tax_key] = deltas.get(tax_key, Decimal("0.00")) + value
        for payment in draft.payments:
            if payment.money_type is None:
                raise ReceiptStateError(
                    "Validated receipt payment is missing its money type."
                )
            payment_key = ("BalanceByMoneyType", 0, None, payment.money_type)
            deltas[payment_key] = (
                deltas.get(payment_key, Decimal("0.00")) + payment.amount
            )

        for (counter_type, tax_id, tax_percent, money_type), value in deltas.items():
            if value == 0:
                continue
            query = select(FiscalDayCounter).where(
                FiscalDayCounter.fiscal_day_id == fiscal_day.id,
                FiscalDayCounter.counter_type == counter_type,
                FiscalDayCounter.currency == draft.currency,
                FiscalDayCounter.tax_id.is_(None)
                if counter_type == "BalanceByMoneyType"
                else FiscalDayCounter.tax_id == tax_id,
                FiscalDayCounter.tax_percent == tax_percent,
                FiscalDayCounter.money_type == money_type,
            )
            counter = session.scalar(query.with_for_update())
            if counter is None:
                session.add(
                    FiscalDayCounter(
                        fiscal_day_id=fiscal_day.id,
                        counter_type=counter_type,
                        currency=draft.currency,
                        tax_id=(
                            None if counter_type == "BalanceByMoneyType" else tax_id
                        ),
                        tax_percent=tax_percent,
                        money_type=money_type,
                        value=value,
                    )
                )
            else:
                counter.value += value

    @staticmethod
    def _validate_tax_configuration(
        session: Session,
        device_id: UUID,
        draft: ReceiptDraft,
        receipt_date_local: datetime,
    ) -> None:
        issues: list[ValidationIssue] = []
        for index, tax in enumerate(draft.taxes):
            if tax.tax_id is None:
                continue
            configured_tax = session.scalar(
                select(DeviceTax)
                .where(
                    DeviceTax.device_id == device_id,
                    DeviceTax.tax_id == tax.tax_id,
                    DeviceTax.valid_from <= receipt_date_local.date(),
                    (DeviceTax.valid_till.is_(None))
                    | (DeviceTax.valid_till >= receipt_date_local.date()),
                )
                .order_by(DeviceTax.valid_from.desc())
                .limit(1)
            )
            if configured_tax is None or configured_tax.tax_percent != tax.tax_percent:
                issues.append(
                    ValidationIssue(
                        "TAX_CONFIGURATION_MISMATCH",
                        f"taxes[{index}]",
                        "Tax ID and percentage must match the device configuration "
                        "valid on the receipt date.",
                    )
                )
        if issues:
            raise ReceiptValidationError(tuple(issues))

    @staticmethod
    def _validate_credit_debit_reference(
        session: Session,
        business_id: UUID,
        draft: ReceiptDraft,
        receipt_date_local: datetime,
    ) -> Receipt | None:
        if draft.receipt_type.value not in {"CreditNote", "DebitNote"}:
            return None

        reference = draft.credit_debit_ref
        if reference is None:
            raise ReceiptValidationError(
                (
                    ValidationIssue(
                        "CREDIT_DEBIT_REFERENCE_REQUIRED",
                        "credit_debit_ref",
                        "Credit and debit notes require a reference to an accepted "
                        "receipt in this business account.",
                    ),
                )
            )

        predicates = []
        try:
            predicates.append(Receipt.id == UUID(reference))
        except ValueError:
            if reference.isdecimal() and len(reference) <= 19:
                predicates.append(Receipt.fdms_receipt_id == int(reference))
        if not predicates:
            raise ReceiptValidationError(
                (
                    ValidationIssue(
                        "INVALID_CREDIT_DEBIT_REFERENCE",
                        "credit_debit_ref",
                        "Reference must be an internal receipt UUID or FDMS "
                        "receipt ID.",
                    ),
                )
            )

        original = session.scalar(
            select(Receipt)
            .where(
                Receipt.business_id == business_id,
                or_(*predicates),
            )
            .with_for_update()
        )
        if (
            original is None
            or original.status != "accepted"
            or original.fdms_receipt_id is None
        ):
            raise ReceiptValidationError(
                (
                    ValidationIssue(
                        "ORIGINAL_RECEIPT_NOT_ACCEPTED",
                        "credit_debit_ref",
                        "Referenced receipt must exist in this business and be "
                        "accepted by FDMS.",
                    ),
                )
            )
        if original.currency != draft.currency:
            raise ReceiptValidationError(
                (
                    ValidationIssue(
                        "ORIGINAL_RECEIPT_CURRENCY_MISMATCH",
                        "currency",
                        "Credit and debit notes must use the original receipt "
                        "currency.",
                    ),
                )
            )

        age_limit = _one_year_before(receipt_date_local.date())
        if (
            original.receipt_date_local.date() > receipt_date_local.date()
            or original.receipt_date_local.date() < age_limit
        ):
            raise ReceiptValidationError(
                (
                    ValidationIssue(
                        "ORIGINAL_RECEIPT_DATE_INVALID",
                        "credit_debit_ref",
                        "Referenced receipt must not be in the future or older than "
                        "12 months.",
                    ),
                )
            )

        original_tax_ids = set(
            session.scalars(
                select(ReceiptTaxRecord.tax_id).where(
                    ReceiptTaxRecord.receipt_id == original.id
                )
            ).all()
        )
        if any(tax.tax_id not in original_tax_ids for tax in draft.taxes):
            raise ReceiptValidationError(
                (
                    ValidationIssue(
                        "ORIGINAL_RECEIPT_TAX_MISMATCH",
                        "taxes",
                        "Credit and debit notes may only use tax IDs present on "
                        "the original receipt.",
                    ),
                )
            )

        if draft.receipt_type.value == "CreditNote":
            prior_credits = session.scalar(
                select(func.coalesce(func.sum(Receipt.receipt_total), 0)).where(
                    Receipt.original_receipt_id == original.id,
                    Receipt.receipt_type == "CreditNote",
                    Receipt.status != "failed",
                )
            )
            remaining = original.receipt_total + Decimal(prior_credits or 0)
            if abs(draft.total) > remaining:
                raise ReceiptValidationError(
                    (
                        ValidationIssue(
                            "CREDIT_NOTE_EXCEEDS_ORIGINAL",
                            "total",
                            "Total credit notes must not exceed the original receipt "
                            "amount.",
                        ),
                    )
                )
        return original


def _one_year_before(value: date) -> date:
    year = value.year - 1
    day = min(value.day, calendar.monthrange(year, value.month)[1])
    return value.replace(year=year, day=day)

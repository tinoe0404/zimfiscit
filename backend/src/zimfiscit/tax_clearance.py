from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from zimfiscit.models import ComplianceObligation, TaxClearanceCertificate

EXPIRING_SOON_DAYS = 30
CRITICAL_EXPIRY_DAYS = 7
ALLOWED_OBLIGATION_TYPES = frozenset(
    {"VAT", "PAYE", "QPD", "ITF263_RENEWAL", "INCOME_TAX", "OTHER"}
)


@dataclass(frozen=True)
class TaxClearanceWarning:
    code: str
    severity: str
    title: str
    detail: str


def effective_certificate_status(cert: TaxClearanceCertificate, *, today: date) -> str:
    if cert.status == "revoked":
        return "revoked"
    if cert.expiry_date < today:
        return "expired"
    if (cert.expiry_date - today).days <= EXPIRING_SOON_DAYS:
        return "expiring_soon"
    return "valid"


def days_until_expiry(cert: TaxClearanceCertificate, *, today: date) -> int:
    return (cert.expiry_date - today).days


def effective_obligation_status(
    obligation: ComplianceObligation, *, today: date
) -> str:
    if obligation.status == "completed":
        return "completed"
    if obligation.due_date < today:
        return "overdue"
    return "pending"


def compute_tax_clearance_warnings(
    certificates: list[TaxClearanceCertificate],
    obligations: list[ComplianceObligation],
    *,
    today: date,
) -> list[TaxClearanceWarning]:
    warnings: list[TaxClearanceWarning] = []
    active_certs = [c for c in certificates if c.status == "active"]
    valid_certs = [
        c
        for c in active_certs
        if effective_certificate_status(c, today=today) in {"valid", "expiring_soon"}
    ]

    if not active_certs:
        warnings.append(
            TaxClearanceWarning(
                code="NO_ITF263_ON_FILE",
                severity="Warning",
                title="No ITF263 certificate recorded",
                detail=(
                    "Add your current ZIMRA ITF263 Tax Clearance certificate "
                    "to track expiry and avoid 30% withholding tax."
                ),
            )
        )
    elif not valid_certs:
        latest = max(active_certs, key=lambda c: c.expiry_date)
        warnings.append(
            TaxClearanceWarning(
                code="ITF263_EXPIRED",
                severity="Critical",
                title=f"ITF263 {latest.certificate_number} expired",
                detail=(
                    f"Expired on {latest.expiry_date.isoformat()}. Renew with "
                    "ZIMRA TaRMS immediately to avoid 30% withholding tax."
                ),
            )
        )
    else:
        best = max(valid_certs, key=lambda c: c.expiry_date)
        remaining = days_until_expiry(best, today=today)
        if remaining <= EXPIRING_SOON_DAYS:
            severity = "Critical" if remaining <= CRITICAL_EXPIRY_DAYS else "Warning"
            warnings.append(
                TaxClearanceWarning(
                    code="ITF263_EXPIRING_SOON",
                    severity=severity,
                    title=(
                        f"ITF263 {best.certificate_number} expires "
                        f"in {remaining} day(s)"
                    ),
                    detail=(
                        f"Expires on {best.expiry_date.isoformat()}. Prepare "
                        "ZIMRA TaRMS renewal before corporate buyers withhold 30%."
                    ),
                )
            )

    overdue = [
        ob
        for ob in obligations
        if effective_obligation_status(ob, today=today) == "overdue"
    ]
    if overdue:
        warnings.append(
            TaxClearanceWarning(
                code="OBLIGATIONS_OVERDUE",
                severity="Critical",
                title=f"{len(overdue)} overdue compliance obligation(s)",
                detail=(
                    "Complete overdue VAT, PAYE, or QPD items to keep your "
                    "tax clearance standing current."
                ),
            )
        )

    return warnings

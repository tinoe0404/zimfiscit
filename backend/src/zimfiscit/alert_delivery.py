from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import smtplib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from uuid import UUID
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.audit import record_audit_log
from zimfiscit.models import (
    Alert,
    AlertContact,
    AuditLog,
    Business,
    ComplianceObligation,
    Device,
    TaxClearanceCertificate,
    WebhookDelivery,
    WebhookEndpoint,
)
from zimfiscit.tax_clearance import compute_tax_clearance_warnings

MAX_WEBHOOK_ATTEMPTS = 5
RETRY_BACKOFF_SECONDS = (60, 300, 900, 3600)
ALLOWED_WEBHOOK_EVENTS = frozenset(
    {
        "alert.opened",
        "alert.acknowledged",
        "alert.resolved",
        "tax_clearance.warning",
    }
)


@dataclass(frozen=True)
class AlertDeliverySummary:
    webhooks_enqueued: int = 0
    webhooks_delivered: int = 0
    webhooks_failed: int = 0
    emails_sent: int = 0
    emails_failed: int = 0


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int = 587
    from_address: str = "alerts@zimfiscit.local"
    username: str | None = None
    password: str | None = None
    use_tls: bool = True


WebhookSender = Callable[[str, bytes, dict[str, str]], int]
EmailSender = Callable[[SmtpConfig, str, str, str], None]


def _default_webhook_sender(url: str, body: bytes, headers: dict[str, str]) -> int:
    response = httpx.post(url, content=body, headers=headers, timeout=10.0)
    return response.status_code


def _default_email_sender(
    config: SmtpConfig, recipient: str, subject: str, body: str
) -> None:
    message = EmailMessage()
    message["From"] = config.from_address
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    with smtplib.SMTP(config.host, config.port, timeout=10) as client:
        if config.use_tls:
            client.starttls()
        if config.username and config.password:
            client.login(config.username, config.password)
        client.send_message(message)


def generate_webhook_secret() -> tuple[str, str]:
    """Return a one-time plaintext webhook secret and its SHA-256 hex digest."""
    plaintext = f"whsec_{secrets.token_urlsafe(32)}"
    secret_hash = hashlib.sha256(plaintext.encode("utf-8")).hexdigest()
    return plaintext, secret_hash


def sign_webhook_payload(secret_hash: str, timestamp: str, body: bytes) -> str:
    """Sign a webhook payload using the stored secret digest as the HMAC key."""
    signed = f"{timestamp}.".encode() + body
    return hmac.new(secret_hash.encode("utf-8"), signed, hashlib.sha256).hexdigest()


class AlertDeliveryService:
    """Dispatches alert notifications via webhooks and optional SMTP email."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        *,
        smtp_config: SmtpConfig | None = None,
        webhook_sender: WebhookSender | None = None,
        email_sender: EmailSender | None = None,
    ) -> None:
        self._sessions = sessions
        self._smtp_config = smtp_config
        self._webhook_sender = webhook_sender or _default_webhook_sender
        self._email_sender = email_sender or _default_email_sender
        self._logger = logging.getLogger("zimfiscit.alert_delivery")

    def enqueue_alert_webhooks(
        self,
        session: Session,
        *,
        alert: Alert,
        device: Device,
        event: str,
    ) -> int:
        if event not in ALLOWED_WEBHOOK_EVENTS:
            raise ValueError(f"Unsupported webhook event: {event}")

        endpoints = session.scalars(
            select(WebhookEndpoint).where(
                WebhookEndpoint.business_id == device.business_id,
                WebhookEndpoint.active.is_(True),
            )
        ).all()
        enqueued = 0
        for endpoint in endpoints:
            if event not in endpoint.events:
                continue
            payload: dict[str, object] = {
                "event": event,
                "alert_id": str(alert.id),
                "device_id": str(device.id),
                "business_id": str(device.business_id),
                "type": alert.type,
                "severity": alert.severity,
                "status": alert.status,
                "details": alert.details,
                "occurred_at": datetime.now(UTC).isoformat(),
            }
            session.add(
                WebhookDelivery(
                    endpoint_id=endpoint.id,
                    event=event,
                    payload=payload,
                    status="queued",
                    attempts=0,
                    next_attempt_at=datetime.now(UTC),
                )
            )
            record_audit_log(
                session,
                actor_type="system",
                actor_id="alert_delivery",
                action="alert.webhook_enqueued",
                device_id=device.id,
                details={
                    "alert_id": str(alert.id),
                    "endpoint_id": str(endpoint.id),
                    "event": event,
                },
            )
            enqueued += 1
        return enqueued

    def enqueue_for_new_alerts(self, alert_ids: tuple[UUID, ...]) -> int:
        if not alert_ids:
            return 0
        enqueued = 0
        with self._sessions.begin() as session:
            rows = session.execute(
                select(Alert, Device)
                .join(Device, Alert.device_id == Device.id)
                .where(Alert.id.in_(alert_ids))
            ).all()
            for alert, device in rows:
                enqueued += self.enqueue_alert_webhooks(
                    session,
                    alert=alert,
                    device=device,
                    event="alert.opened",
                )
        return enqueued

    def process_pending_webhooks(self, *, limit: int = 50) -> tuple[int, int]:
        now = datetime.now(UTC)
        with self._sessions() as session:
            pending_rows = session.execute(
                select(WebhookDelivery, WebhookEndpoint)
                .join(
                    WebhookEndpoint,
                    WebhookDelivery.endpoint_id == WebhookEndpoint.id,
                )
                .where(
                    WebhookDelivery.status == "queued",
                    WebhookEndpoint.active.is_(True),
                    or_(
                        WebhookDelivery.next_attempt_at.is_(None),
                        WebhookDelivery.next_attempt_at <= now,
                    ),
                )
                .order_by(WebhookDelivery.created_at.asc())
                .limit(limit)
            ).all()
            work = [
                (
                    delivery.id,
                    endpoint.id,
                    endpoint.url,
                    endpoint.secret_hash,
                    delivery.event,
                    delivery.payload,
                )
                for delivery, endpoint in pending_rows
            ]

        delivered = 0
        failed = 0
        for delivery_id, endpoint_id, url, secret_hash, event, payload in work:
            body = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode(
                "utf-8"
            )
            timestamp = str(int(datetime.now(UTC).timestamp()))
            signature = sign_webhook_payload(secret_hash, timestamp, body)
            headers = {
                "Content-Type": "application/json",
                "X-Zimfiscit-Event": event,
                "X-Zimfiscit-Timestamp": timestamp,
                "X-Zimfiscit-Signature": f"sha256={signature}",
            }

            response_code: int | None = None
            succeeded = False
            error_message: str | None = None
            try:
                response_code = self._webhook_sender(url, body, headers)
                succeeded = 200 <= response_code < 300
            except Exception as error:
                error_message = str(error)

            with self._sessions.begin() as session:
                delivery = session.get(WebhookDelivery, delivery_id)
                if delivery is None or delivery.status != "queued":
                    continue
                delivery.attempts += 1
                delivery.last_response_code = response_code
                device_id_raw = payload.get("device_id")
                device_uuid = (
                    UUID(device_id_raw) if isinstance(device_id_raw, str) else None
                )
                if succeeded:
                    delivery.status = "delivered"
                    delivery.next_attempt_at = None
                    delivered += 1
                    record_audit_log(
                        session,
                        actor_type="system",
                        actor_id="alert_delivery",
                        action="alert.webhook_delivered",
                        device_id=device_uuid,
                        details={
                            "delivery_id": str(delivery.id),
                            "endpoint_id": str(endpoint_id),
                            "event": event,
                            "http_status": response_code,
                        },
                    )
                elif delivery.attempts >= MAX_WEBHOOK_ATTEMPTS:
                    delivery.status = "failed"
                    delivery.next_attempt_at = None
                    failed += 1
                    record_audit_log(
                        session,
                        actor_type="system",
                        actor_id="alert_delivery",
                        action="alert.webhook_failed",
                        device_id=device_uuid,
                        details={
                            "delivery_id": str(delivery.id),
                            "endpoint_id": str(endpoint_id),
                            "event": event,
                            "attempts": delivery.attempts,
                            "http_status": response_code,
                            "error": error_message,
                        },
                    )
                else:
                    backoff = RETRY_BACKOFF_SECONDS[
                        min(delivery.attempts - 1, len(RETRY_BACKOFF_SECONDS) - 1)
                    ]
                    delivery.next_attempt_at = datetime.now(UTC) + timedelta(
                        seconds=backoff
                    )
        return delivered, failed

    def send_pending_emails(self, *, limit: int = 50) -> tuple[int, int]:
        if self._smtp_config is None:
            return 0, 0

        with self._sessions() as session:
            rows = session.execute(
                select(Alert, Device)
                .join(Device, Alert.device_id == Device.id)
                .where(
                    Alert.status == "open",
                    Alert.last_notified_at.is_(None),
                )
                .order_by(Alert.opened_at.asc())
                .limit(limit)
            ).all()
            pending_alerts = [
                (
                    alert.id,
                    alert.type,
                    alert.severity,
                    alert.details,
                    device.id,
                    device.business_id,
                    device.branch_name or device.serial_no,
                )
                for alert, device in rows
            ]

        sent = 0
        failed = 0
        for (
            alert_id,
            alert_type,
            severity,
            details,
            device_id,
            business_id,
            device_label,
        ) in pending_alerts:
            with self._sessions() as session:
                contacts = session.scalars(
                    select(AlertContact).where(
                        AlertContact.business_id == business_id,
                        AlertContact.channel == "email",
                        AlertContact.active.is_(True),
                    )
                ).all()
                recipients = [contact.address for contact in contacts]

            if not recipients:
                continue

            subject = f"[Zimfiscit] {severity} alert: {alert_type} ({device_label})"
            description = (
                details.get("description") if isinstance(details, dict) else None
            )
            body = (
                f"Device: {device_label}\n"
                f"Alert: {alert_type}\n"
                f"Severity: {severity}\n"
                f"Details: {description or 'Check the Zimfiscit dashboard.'}\n"
            )

            any_sent = False
            for recipient in recipients:
                try:
                    self._email_sender(self._smtp_config, recipient, subject, body)
                    any_sent = True
                    sent += 1
                    with self._sessions.begin() as session:
                        record_audit_log(
                            session,
                            actor_type="system",
                            actor_id="alert_delivery",
                            action="alert.email_delivered",
                            device_id=device_id,
                            details={
                                "alert_id": str(alert_id),
                                "recipient": recipient,
                            },
                        )
                except Exception as error:
                    failed += 1
                    self._logger.warning(
                        "alert_email_delivery_failed",
                        extra={
                            "event": "alert_email_delivery_failed",
                            "alert_id": str(alert_id),
                            "error": str(error),
                        },
                    )
                    with self._sessions.begin() as session:
                        record_audit_log(
                            session,
                            actor_type="system",
                            actor_id="alert_delivery",
                            action="alert.email_failed",
                            device_id=device_id,
                            details={
                                "alert_id": str(alert_id),
                                "recipient": recipient,
                                "error": str(error),
                            },
                        )

            if any_sent:
                with self._sessions.begin() as session:
                    alert = session.get(Alert, alert_id)
                    if alert is not None and alert.last_notified_at is None:
                        alert.last_notified_at = datetime.now(UTC)

        return sent, failed

    def notify_tax_clearance_warnings(
        self, *, today: date | None = None
    ) -> tuple[int, int]:
        """Dispatch daily tax-clearance warnings via webhooks and optional SMTP."""
        target_date = (
            today
            if today is not None
            else datetime.now(ZoneInfo("Africa/Harare")).date()
        )
        day_iso = target_date.isoformat()
        webhooks_enqueued = 0
        emails_sent = 0

        with self._sessions() as session:
            businesses = session.scalars(select(Business)).all()

        for business in businesses:
            with self._sessions.begin() as session:
                certs = list(
                    session.scalars(
                        select(TaxClearanceCertificate).where(
                            TaxClearanceCertificate.business_id == business.id
                        )
                    ).all()
                )
                obligations = list(
                    session.scalars(
                        select(ComplianceObligation).where(
                            ComplianceObligation.business_id == business.id
                        )
                    ).all()
                )
                warnings = compute_tax_clearance_warnings(
                    certs, obligations, today=target_date
                )
                if not warnings:
                    continue

                already_sent = session.scalars(
                    select(AuditLog.details).where(
                        AuditLog.actor_id == str(business.id),
                        AuditLog.action == "tax_clearance.warning_dispatched",
                    )
                ).all()
                sent_keys = {
                    (d.get("code"), d.get("as_of"))
                    for d in already_sent
                    if isinstance(d, dict)
                }

                endpoints = session.scalars(
                    select(WebhookEndpoint).where(
                        WebhookEndpoint.business_id == business.id,
                        WebhookEndpoint.active.is_(True),
                    )
                ).all()
                email_contacts = session.scalars(
                    select(AlertContact).where(
                        AlertContact.business_id == business.id,
                        AlertContact.channel == "email",
                        AlertContact.active.is_(True),
                    )
                ).all()

                for warning in warnings:
                    if (warning.code, day_iso) in sent_keys:
                        continue

                    dispatched_any = False
                    for endpoint in endpoints:
                        if "tax_clearance.warning" not in endpoint.events:
                            continue
                        payload: dict[str, object] = {
                            "event": "tax_clearance.warning",
                            "business_id": str(business.id),
                            "code": warning.code,
                            "severity": warning.severity,
                            "title": warning.title,
                            "detail": warning.detail,
                            "as_of": day_iso,
                            "occurred_at": datetime.now(UTC).isoformat(),
                        }
                        session.add(
                            WebhookDelivery(
                                endpoint_id=endpoint.id,
                                event="tax_clearance.warning",
                                payload=payload,
                                status="queued",
                                attempts=0,
                                next_attempt_at=datetime.now(UTC),
                            )
                        )
                        webhooks_enqueued += 1
                        dispatched_any = True

                    if self._smtp_config is not None and email_contacts:
                        subject = f"[Zimfiscit] {warning.severity}: {warning.title}"
                        body = (
                            f"Business: {business.name} (TIN {business.tin})\n"
                            f"Warning: {warning.title}\n"
                            f"Details: {warning.detail}\n"
                        )
                        for contact in email_contacts:
                            try:
                                self._email_sender(
                                    self._smtp_config, contact.address, subject, body
                                )
                                emails_sent += 1
                                dispatched_any = True
                            except Exception as error:
                                self._logger.warning(
                                    "tax_clearance_email_failed",
                                    extra={
                                        "event": "tax_clearance_email_failed",
                                        "error": str(error),
                                    },
                                )

                    if dispatched_any:
                        record_audit_log(
                            session,
                            actor_type="system",
                            actor_id=str(business.id),
                            action="tax_clearance.warning_dispatched",
                            details={"code": warning.code, "as_of": day_iso},
                        )

        return webhooks_enqueued, emails_sent

    def deliver_for_reconciliation(
        self, created_alert_ids: tuple[UUID, ...]
    ) -> AlertDeliverySummary:
        enqueued = self.enqueue_for_new_alerts(created_alert_ids)
        tc_enqueued, tc_emails = self.notify_tax_clearance_warnings()
        webhooks_delivered, webhooks_failed = self.process_pending_webhooks()
        emails_sent, emails_failed = self.send_pending_emails()
        return AlertDeliverySummary(
            webhooks_enqueued=enqueued + tc_enqueued,
            webhooks_delivered=webhooks_delivered,
            webhooks_failed=webhooks_failed,
            emails_sent=emails_sent + tc_emails,
            emails_failed=emails_failed,
        )

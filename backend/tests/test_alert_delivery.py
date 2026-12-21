from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime
from uuid import uuid4

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from zimfiscit.alert_delivery import (
    MAX_WEBHOOK_ATTEMPTS,
    AlertDeliveryService,
    SmtpConfig,
)
from zimfiscit.alert_service import AlertGenerationService
from zimfiscit.api_keys import ApiKeyScope, ApiKeyService
from zimfiscit.app import create_app
from zimfiscit.models import (
    Alert,
    AuditLog,
    Base,
    Business,
    Device,
    TaxClearanceCertificate,
    WebhookDelivery,
)


def _setup() -> tuple[sessionmaker[Session], Business, Business, Device, ApiKeyService]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        business = Business(name="Harare Retail", tin="1234567890")
        other = Business(name="Other Corp", tin="0987654321")
        session.add_all([business, other])
        session.flush()
        device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=10001,
            serial_no="DEV-001",
            model_name="Server",
            model_version="v1",
            status="blocked",
            branch_name="Main",
        )
        session.add(device)
        session.add(
            TaxClearanceCertificate(
                business_id=business.id,
                certificate_number="ITF263-VALID",
                tax_year=2026,
                issued_date=date(2026, 1, 1),
                expiry_date=date(2027, 12, 31),
                status="active",
            )
        )
    return sessions, business, other, device, ApiKeyService(sessions)


def test_alert_contacts_webhooks_and_audit_logs_api() -> None:
    sessions, business, other, device, keys = _setup()
    with sessions.begin() as session:
        alert = Alert(
            device_id=device.id,
            type="device_blocked",
            severity="Critical",
            status="open",
        )
        session.add(alert)
        session.flush()
        alert_id = alert.id

    key = keys.issue(business_id=business.id, name="ERP", scope=ApiKeyScope.BUSINESS)
    other_key = keys.issue(
        business_id=other.id, name="Other", scope=ApiKeyScope.BUSINESS
    )
    auth = f"Bearer {key.token}"
    other_auth = f"Bearer {other_key.token}"
    app = create_app(session_factory=sessions)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            contact = await client.post(
                "/api/v1/alert-contacts",
                headers={"Authorization": auth},
                json={"channel": "email", "address": "Alerts@Harare.co.zw"},
            )
            assert contact.status_code == 201
            contact_body = contact.json()
            assert contact_body["address"] == "alerts@harare.co.zw"

            contacts = await client.get(
                "/api/v1/alert-contacts",
                headers={"Authorization": auth},
            )
            assert contacts.status_code == 200
            assert len(contacts.json()) == 1

            endpoint = await client.post(
                "/api/v1/webhook-endpoints",
                headers={"Authorization": auth},
                json={
                    "url": "https://hooks.example.com/zimfiscit",
                    "events": ["alert.opened", "alert.acknowledged", "alert.resolved"],
                },
            )
            assert endpoint.status_code == 201
            endpoint_body = endpoint.json()
            assert endpoint_body["secret"].startswith("whsec_")

            endpoints = await client.get(
                "/api/v1/webhook-endpoints",
                headers={"Authorization": auth},
            )
            assert endpoints.status_code == 200
            assert "secret" not in endpoints.json()[0]

            ack = await client.post(
                f"/api/v1/alerts/{alert_id}/acknowledge",
                headers={"Authorization": auth},
            )
            assert ack.status_code == 200

            res = await client.post(
                f"/api/v1/alerts/{alert_id}/resolve",
                headers={"Authorization": auth},
            )
            assert res.status_code == 200

            deliveries = await client.get(
                "/api/v1/webhook-deliveries",
                headers={"Authorization": auth},
            )
            assert deliveries.status_code == 200
            events = [d["event"] for d in deliveries.json()]
            assert "alert.acknowledged" in events
            assert "alert.resolved" in events

            other_deliveries = await client.get(
                "/api/v1/webhook-deliveries",
                headers={"Authorization": other_auth},
            )
            assert other_deliveries.status_code == 200
            assert other_deliveries.json() == []

            logs = await client.get(
                "/api/v1/audit-logs",
                headers={"Authorization": auth},
            )
            assert logs.status_code == 200
            actions = [entry["action"] for entry in logs.json()]
            assert "alert.acknowledged" in actions
            assert "alert.resolved" in actions
            assert "alert.webhook_enqueued" in actions

            del_contact = await client.delete(
                f"/api/v1/alert-contacts/{contact_body['id']}",
                headers={"Authorization": auth},
            )
            assert del_contact.status_code == 204

            del_ep = await client.delete(
                f"/api/v1/webhook-endpoints/{endpoint_body['id']}",
                headers={"Authorization": auth},
            )
            assert del_ep.status_code == 204

    asyncio.run(scenario())


def test_alert_delivery_service_delivers_retries_and_sends_emails() -> None:
    sessions, business, _, device, keys = _setup()
    key = keys.issue(business_id=business.id, name="ERP", scope=ApiKeyScope.BUSINESS)
    auth = f"Bearer {key.token}"
    app = create_app(session_factory=sessions)

    async def create_targets() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            await client.post(
                "/api/v1/alert-contacts",
                headers={"Authorization": auth},
                json={"channel": "email", "address": "ops@harare.co.zw"},
            )
            await client.post(
                "/api/v1/webhook-endpoints",
                headers={"Authorization": auth},
                json={
                    "url": "https://hooks.example.com/alerts",
                    "events": ["alert.opened"],
                },
            )

    asyncio.run(create_targets())

    reconciled = AlertGenerationService(sessions).reconcile_all()
    assert len(reconciled.created_alert_ids) == 1

    webhook_calls: list[tuple[str, dict[str, str]]] = []
    email_calls: list[tuple[str, str, str]] = []

    def fake_webhook(url: str, body: bytes, headers: dict[str, str]) -> int:
        del body
        webhook_calls.append((url, headers))
        return 200

    def fake_email(_cfg: SmtpConfig, recipient: str, subject: str, body: str) -> None:
        email_calls.append((recipient, subject, body))

    delivery_service = AlertDeliveryService(
        sessions,
        smtp_config=SmtpConfig(host="smtp.example.com"),
        webhook_sender=fake_webhook,
        email_sender=fake_email,
    )
    summary = delivery_service.deliver_for_reconciliation(reconciled.created_alert_ids)
    assert summary.webhooks_enqueued == 1
    assert summary.webhooks_delivered == 1
    assert summary.webhooks_failed == 0
    assert summary.emails_sent == 1
    assert summary.emails_failed == 0
    assert len(webhook_calls) == 1
    assert webhook_calls[0][1]["X-Zimfiscit-Event"] == "alert.opened"
    assert webhook_calls[0][1]["X-Zimfiscit-Signature"].startswith("sha256=")
    assert len(email_calls) == 1
    assert email_calls[0][0] == "ops@harare.co.zw"

    # Second run should not re-send already notified email
    summary2 = delivery_service.deliver_for_reconciliation(())
    assert summary2.emails_sent == 0

    with sessions() as session:
        deliveries = session.scalars(select(WebhookDelivery)).all()
        assert len(deliveries) == 1
        assert deliveries[0].status == "delivered"
        assert deliveries[0].last_response_code == 200
        audit_actions = set(session.scalars(select(AuditLog.action)).all())
        assert "alert.webhook_delivered" in audit_actions
        assert "alert.email_delivered" in audit_actions


def test_webhook_delivery_marks_failed_after_max_attempts() -> None:
    sessions, business, _, device, keys = _setup()
    key = keys.issue(business_id=business.id, name="ERP", scope=ApiKeyScope.BUSINESS)
    auth = f"Bearer {key.token}"
    app = create_app(session_factory=sessions)

    async def create_endpoint() -> str:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            res = await client.post(
                "/api/v1/webhook-endpoints",
                headers={"Authorization": auth},
                json={
                    "url": "https://hooks.example.com/fail",
                    "events": ["alert.opened"],
                },
            )
            return str(res.json()["id"])

    endpoint_id = asyncio.run(create_endpoint())
    with sessions.begin() as session:
        session.add(
            WebhookDelivery(
                id=uuid4(),
                endpoint_id=uuid4() if False else __import__("uuid").UUID(endpoint_id),
                event="alert.opened",
                payload={"device_id": str(device.id)},
                status="queued",
                attempts=MAX_WEBHOOK_ATTEMPTS - 1,
                next_attempt_at=datetime.now(UTC),
            )
        )

    service = AlertDeliveryService(
        sessions,
        webhook_sender=lambda _u, _b, _h: 500,
    )
    delivered, failed = service.process_pending_webhooks()
    assert delivered == 0
    assert failed == 1

    with sessions() as session:
        delivery = session.scalar(select(WebhookDelivery))
        assert delivery is not None
        assert delivery.status == "failed"
        assert delivery.attempts == MAX_WEBHOOK_ATTEMPTS
        assert delivery.last_response_code == 500

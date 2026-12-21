from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta
from decimal import Decimal

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from zimfiscit.alert_delivery import AlertDeliveryService, SmtpConfig
from zimfiscit.api_keys import ApiKeyScope, ApiKeyService
from zimfiscit.app import create_app
from zimfiscit.models import (
    AlertContact,
    AuditLog,
    Base,
    Business,
    Device,
    FiscalDay,
    Receipt,
    ReceiptTax,
    WebhookDelivery,
    WebhookEndpoint,
)


def _setup() -> tuple[sessionmaker[Session], Business, Business, ApiKeyService]:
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
    return sessions, business, other, ApiKeyService(sessions)


def test_tax_clearance_certificates_obligations_and_warnings() -> None:
    sessions, business, other, keys = _setup()
    key = keys.issue(business_id=business.id, name="ERP", scope=ApiKeyScope.BUSINESS)
    other_key = keys.issue(
        business_id=other.id, name="Other", scope=ApiKeyScope.BUSINESS
    )
    auth = f"Bearer {key.token}"
    other_auth = f"Bearer {other_key.token}"
    app = create_app(session_factory=sessions)

    today = date.today()
    soon_expiry = today + timedelta(days=5)
    past_due = today - timedelta(days=3)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            initial = await client.get(
                "/api/v1/tax-clearance",
                headers={"Authorization": auth},
            )
            assert initial.status_code == 200
            assert initial.json()["warnings"][0]["code"] == "NO_ITF263_ON_FILE"

            cert = await client.post(
                "/api/v1/tax-clearance/certificates",
                headers={"Authorization": auth},
                json={
                    "certificate_number": "ITF263-2026-001",
                    "tax_year": 2026,
                    "issued_date": (today - timedelta(days=30)).isoformat(),
                    "expiry_date": soon_expiry.isoformat(),
                    "verification_code": "ZIMRA-VER-991",
                    "notes": "Annual clearance",
                },
            )
            assert cert.status_code == 201
            cert_body = cert.json()
            assert cert_body["effective_status"] == "expiring_soon"

            obligation = await client.post(
                "/api/v1/tax-clearance/obligations",
                headers={"Authorization": auth},
                json={
                    "obligation_type": "VAT",
                    "title": "Monthly VAT Return",
                    "period_label": "Nov 2026",
                    "due_date": past_due.isoformat(),
                },
            )
            assert obligation.status_code == 201
            ob_body = obligation.json()
            assert ob_body["effective_status"] == "overdue"

            overview = await client.get(
                "/api/v1/tax-clearance",
                headers={"Authorization": auth},
            )
            assert overview.status_code == 200
            codes = {w["code"] for w in overview.json()["warnings"]}
            assert "ITF263_EXPIRING_SOON" in codes
            assert "OBLIGATIONS_OVERDUE" in codes

            # Other business stays isolated
            other_overview = await client.get(
                "/api/v1/tax-clearance",
                headers={"Authorization": other_auth},
            )
            assert other_overview.status_code == 200
            assert other_overview.json()["certificates"] == []
            assert other_overview.json()["obligations"] == []

            completed = await client.post(
                f"/api/v1/tax-clearance/obligations/{ob_body['id']}/complete",
                headers={"Authorization": auth},
            )
            assert completed.status_code == 200
            assert completed.json()["effective_status"] == "completed"

            revoked = await client.post(
                f"/api/v1/tax-clearance/certificates/{cert_body['id']}/revoke",
                headers={"Authorization": auth},
            )
            assert revoked.status_code == 200
            assert revoked.json()["effective_status"] == "revoked"

            deleted_ob = await client.delete(
                f"/api/v1/tax-clearance/obligations/{ob_body['id']}",
                headers={"Authorization": auth},
            )
            assert deleted_ob.status_code == 204

            deleted_cert = await client.delete(
                f"/api/v1/tax-clearance/certificates/{cert_body['id']}",
                headers={"Authorization": auth},
            )
            assert deleted_cert.status_code == 204

    asyncio.run(scenario())

    with sessions() as session:
        actions = set(session.scalars(select(AuditLog.action)).all())
        assert "tax_clearance.certificate_created" in actions
        assert "tax_clearance.obligation_completed" in actions
        assert "tax_clearance.certificate_revoked" in actions


def test_tax_clearance_document_upload_download_and_period_summary() -> None:
    sessions, business, _, keys = _setup()
    key = keys.issue(business_id=business.id, name="ERP", scope=ApiKeyScope.BUSINESS)
    auth = f"Bearer {key.token}"
    app = create_app(session_factory=sessions)

    today = date.today()
    with sessions.begin() as session:
        dev = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=10001,
            serial_no="DEV-001",
            model_name="Server",
            model_version="v1",
            status="active",
        )
        session.add(dev)
        session.flush()
        fd = FiscalDay(device_id=dev.id, fiscal_day_no=1, status="Opened")
        session.add(fd)
        session.flush()
        rec = Receipt(
            business_id=business.id,
            device_id=dev.id,
            fiscal_day_id=fd.id,
            receipt_global_no=1,
            receipt_counter=1,
            invoice_no="INV-TC-1",
            receipt_type="FiscalInvoice",
            currency="USD",
            receipt_total=Decimal("25.50"),
            request_hash=b"0" * 32,
            request_payload={},
            receipt_date_local=datetime.combine(today, datetime.min.time()),
            lines_tax_inclusive=True,
            print_form="Receipt48",
            status="queued",
        )
        session.add(rec)
        session.flush()
        session.add(
            ReceiptTax(
                receipt_id=rec.id,
                tax_id=2,
                tax_code="Z",
                tax_percent=Decimal("0.00"),
                tax_amount=Decimal("0.00"),
                sales_amount_with_tax=Decimal("25.50"),
            )
        )

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            cert = await client.post(
                "/api/v1/tax-clearance/certificates",
                headers={"Authorization": auth},
                json={
                    "certificate_number": "ITF263-DOC-1",
                    "tax_year": today.year,
                    "issued_date": today.isoformat(),
                    "expiry_date": (today + timedelta(days=90)).isoformat(),
                },
            )
            assert cert.status_code == 201
            cert_id = cert.json()["id"]
            assert cert.json()["has_document"] is False

            bad_upload = await client.post(
                f"/api/v1/tax-clearance/certificates/{cert_id}/document",
                headers={"Authorization": auth},
                files={"file": ("bad.txt", b"not a pdf", "text/plain")},
            )
            assert bad_upload.status_code == 422

            pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n%%EOF"
            good_upload = await client.post(
                f"/api/v1/tax-clearance/certificates/{cert_id}/document",
                headers={"Authorization": auth},
                files={"file": ("itf263.pdf", pdf_bytes, "application/pdf")},
            )
            assert good_upload.status_code == 200
            assert good_upload.json()["has_document"] is True
            assert good_upload.json()["document_filename"] == "itf263.pdf"

            downloaded = await client.get(
                f"/api/v1/tax-clearance/certificates/{cert_id}/document",
                headers={"Authorization": auth},
            )
            assert downloaded.status_code == 200
            assert downloaded.content == pdf_bytes
            assert downloaded.headers["content-type"].startswith("application/pdf")

            summary = await client.get(
                f"/api/v1/tax-clearance/period-summary?from_date={today.isoformat()}&to_date={today.isoformat()}",
                headers={"Authorization": auth},
            )
            assert summary.status_code == 200
            s_body = summary.json()
            assert s_body["provisional"] is True
            assert s_body["zimra_verified"] is False
            assert s_body["currencies"] == [
                {
                    "currency": "USD",
                    "receipt_count": 1,
                    "queued_count": 1,
                    "accepted_count": 0,
                    "gross_sales": "25.50",
                }
            ]
            assert len(s_body["tax_breakdown"]) == 1
            assert s_body["tax_breakdown"][0]["tax_code"] == "Z"

    asyncio.run(scenario())


def test_worker_dispatches_tax_clearance_warnings_once_per_day() -> None:
    sessions, business, _, _ = _setup()
    with sessions.begin() as session:
        session.add(
            AlertContact(
                business_id=business.id,
                channel="email",
                address="finance@harare.co.zw",
                active=True,
            )
        )
        session.add(
            WebhookEndpoint(
                business_id=business.id,
                url="https://hooks.example.com/tc",
                secret_hash="abc",
                events=["tax_clearance.warning"],
                active=True,
            )
        )

    emails: list[tuple[str, str]] = []
    delivery = AlertDeliveryService(
        sessions,
        smtp_config=SmtpConfig(host="smtp.example.com"),
        email_sender=lambda _cfg, to, subj, _body: emails.append((to, subj)),
    )

    today = date(2026, 12, 21)
    enqueued_1, sent_1 = delivery.notify_tax_clearance_warnings(today=today)
    assert enqueued_1 == 1
    assert sent_1 == 1
    assert len(emails) == 1

    # Same day should deduplicate
    enqueued_2, sent_2 = delivery.notify_tax_clearance_warnings(today=today)
    assert enqueued_2 == 0
    assert sent_2 == 0

    with sessions() as session:
        deliveries = session.scalars(select(WebhookDelivery)).all()
        assert len(deliveries) == 1
        assert deliveries[0].event == "tax_clearance.warning"

from __future__ import annotations

import asyncio
from datetime import date, timedelta

import httpx
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from zimfiscit.api_keys import ApiKeyScope, ApiKeyService
from zimfiscit.app import create_app
from zimfiscit.models import AuditLog, Base, Business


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

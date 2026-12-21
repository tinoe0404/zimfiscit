from __future__ import annotations

import asyncio

import httpx
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from zimfiscit.app import create_app
from zimfiscit.config import Settings
from zimfiscit.models import Base


def test_rate_limit_blocks_excess_auth_requests_and_allows_health() -> None:
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": "s" * 32,
            "RATE_LIMIT_AUTH_PER_MINUTE": "2",
            "RATE_LIMIT_API_PER_MINUTE": "50",
        }
    )
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    app = create_app(settings=settings, session_factory=sessionmaker(engine))

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            for _ in range(2):
                resp = await client.post(
                    "/api/v1/dashboard-auth/login",
                    headers={"X-Dashboard-BFF-Secret": "s" * 32},
                    json={"email": "nobody@example.com", "password": "wrong"},
                )
                assert resp.status_code == 401

            limited = await client.post(
                "/api/v1/dashboard-auth/login",
                headers={"X-Dashboard-BFF-Secret": "s" * 32},
                json={"email": "nobody@example.com", "password": "wrong"},
            )
            assert limited.status_code == 429
            assert limited.json()["code"] == "RATE_LIMIT_EXCEEDED"
            assert int(limited.headers["retry-after"]) >= 1

            health = await client.get("/health/live")
            assert health.status_code == 200

    asyncio.run(scenario())


def test_security_headers_and_hsts_in_production() -> None:
    dev_settings = Settings.from_env(
        {"APP_ENV": "development", "DATABASE_URL": "sqlite:///:memory:"}
    )
    prod_settings = Settings.from_env(
        {
            "APP_ENV": "production",
            "DATABASE_URL": "postgresql+psycopg://user:pass@localhost/zimfiscit",
        }
    )
    dev_app = create_app(settings=dev_settings)
    prod_app = create_app(settings=prod_settings)

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=dev_app), base_url="http://testserver"
        ) as dev_client:
            r_dev = await dev_client.get("/api/v1/business")
            assert r_dev.headers["x-content-type-options"] == "nosniff"
            assert r_dev.headers["x-frame-options"] == "DENY"
            assert r_dev.headers["referrer-policy"] == "strict-origin-when-cross-origin"
            assert r_dev.headers["cache-control"] == "no-store"
            assert "strict-transport-security" not in r_dev.headers

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=prod_app), base_url="http://testserver"
        ) as prod_client:
            r_prod = await prod_client.get("/health/ready")
            assert "strict-transport-security" in r_prod.headers
            assert r_prod.status_code == 200
            assert r_prod.json() == {"status": "ready", "environment": "production"}

    asyncio.run(scenario())


def test_readiness_returns_503_when_database_fails() -> None:
    settings = Settings.from_env(
        {"APP_ENV": "test", "DATABASE_URL": "sqlite:///:memory:"}
    )

    def broken_session() -> None:
        raise RuntimeError("db down")

    app = create_app(settings=settings, session_factory=broken_session)  # type: ignore[arg-type]

    async def scenario() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            resp = await client.get("/health/ready")
            assert resp.status_code == 503
            assert resp.json()["reason"] == "database_unavailable"

    asyncio.run(scenario())

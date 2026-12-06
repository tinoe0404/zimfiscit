from __future__ import annotations

import asyncio
import os
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Barrier
from uuid import UUID, uuid4

import httpx
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import Engine, create_engine, inspect, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.alert_service import AlertGenerationService
from zimfiscit.api_keys import ApiKeyScope, ApiKeyService
from zimfiscit.app import create_app
from zimfiscit.models import (
    Alert,
    Base,
    Business,
    Device,
    DeviceTax,
    FiscalDay,
    FiscalDayCounter,
    Receipt,
)
from zimfiscit.receipt_service import (
    ReceiptSubmissionResult,
    ReceiptSubmissionService,
)
from zimfiscit.receipt_store import SqlAlchemyReceiptStore
from zimfiscit.validation import (
    ReceiptDraft,
    ReceiptLine,
    ReceiptPayment,
    ReceiptTax,
    ReceiptType,
)
from zimfiscit.worker import FdmsAcknowledgement

ISSUED_AT = datetime(2026, 12, 5, 10, 0)


@pytest.fixture(scope="module")
def postgres_database() -> Iterator[tuple[sessionmaker[Session], Engine]]:
    database_url = os.environ.get("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("Set TEST_DATABASE_URL to run PostgreSQL integration tests.")

    url = make_url(database_url)
    if url.get_backend_name() != "postgresql":
        pytest.fail("TEST_DATABASE_URL must use PostgreSQL.")

    admin_engine = create_engine(url)
    schema = f"zimfiscit_test_{uuid4().hex}"
    with admin_engine.begin() as connection:
        connection.exec_driver_sql(f'CREATE SCHEMA "{schema}"')

    test_url = url.update_query_dict({"options": f"-c search_path={schema}"})
    engine = create_engine(test_url, pool_pre_ping=True)
    try:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        with engine.connect() as migration_connection:
            config.attributes["connection"] = migration_connection
            command.upgrade(config, "head")

        yield sessionmaker(engine, expire_on_commit=False), engine
    finally:
        engine.dispose()
        with admin_engine.begin() as connection:
            connection.exec_driver_sql(f'DROP SCHEMA "{schema}" CASCADE')
        admin_engine.dispose()


def _seed(
    sessions: sessionmaker[Session],
) -> tuple[Business, Device]:
    with sessions.begin() as session:
        business = Business(
            name="PostgreSQL integration",
            tin=f"{uuid4().int % 10**10:010d}",
        )
        session.add(business)
        session.flush()
        device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=uuid4().int % (2**31 - 1) + 1,
            serial_no=f"PG-{uuid4().hex[:12]}",
            model_name="Integration model",
            model_version="1",
            status="active",
        )
        session.add(device)
        session.flush()
        session.add(
            DeviceTax(
                device_id=device.id,
                tax_id=1,
                tax_name="Exempt",
                tax_percent=None,
                valid_from=date(2020, 1, 1),
            )
        )
        session.add(FiscalDay(device_id=device.id, fiscal_day_no=1, status="Opened"))
        session.flush()
        return business, device


def _draft(invoice_no: str) -> ReceiptDraft:
    amount = Decimal("1.00")
    return ReceiptDraft(
        receipt_type=ReceiptType.FISCAL_INVOICE,
        invoice_no=invoice_no,
        currency="USD",
        total=amount,
        lines=(
            ReceiptLine(
                amount,
                line_type="Sale",
                name="Product",
                quantity=Decimal("1"),
                tax_id=1,
            ),
        ),
        taxes=(ReceiptTax(amount, tax_id=1),),
        payments=(ReceiptPayment(amount, "Cash"),),
        vat_registered=False,
    )


async def _request(
    app: FastAPI,
    *,
    token: str,
    path: str,
) -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        return await client.get(path, headers={"Authorization": f"Bearer {token}"})


async def _post_request(
    app: FastAPI,
    *,
    token: str,
    path: str,
) -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        return await client.post(path, headers={"Authorization": f"Bearer {token}"})


def _get(app: FastAPI, *, token: str, path: str) -> httpx.Response:
    return asyncio.run(_request(app, token=token, path=path))


def _seed_device(
    sessions: sessionmaker[Session],
    *,
    business_id: UUID,
    zimra_device_id: int,
) -> Device:
    with sessions.begin() as session:
        device = Device(
            business_id=business_id,
            environment="test",
            zimra_device_id=zimra_device_id,
            serial_no=f"PG-{uuid4().hex[:12]}",
            model_name="Integration model",
            model_version="1",
            status="active",
        )
        session.add(device)
        session.flush()
        session.add(
            DeviceTax(
                device_id=device.id,
                tax_id=1,
                tax_name="Exempt",
                tax_percent=None,
                valid_from=date(2020, 1, 1),
            )
        )
        session.add(FiscalDay(device_id=device.id, fiscal_day_no=1, status="Opened"))
        session.flush()
        return device


def _submit(
    sessions: sessionmaker[Session],
    *,
    business: Business,
    device: Device,
    invoice_no: str,
) -> ReceiptSubmissionResult:
    result, created = ReceiptSubmissionService(sessions).submit(
        business_id=business.id,
        device_id=device.id,
        draft=_draft(invoice_no),
        receipt_date_local=ISSUED_AT,
    )
    assert created
    return result


def test_postgres_migrations_create_current_schema(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    _, engine = postgres_database
    inspector = inspect(engine)

    assert set(inspector.get_table_names()) >= set(Base.metadata.tables)
    receipt_columns = {column["name"] for column in inspector.get_columns("receipts")}
    assert {"original_receipt_id", "lease_until"} <= receipt_columns


def test_parallel_submissions_reserve_unique_contiguous_numbers(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    business, device = _seed(sessions)
    service = ReceiptSubmissionService(sessions)
    request_count = 8
    start = Barrier(request_count)

    def submit(invoice_no: str) -> tuple[ReceiptSubmissionResult, bool]:
        start.wait(timeout=10)
        return service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=_draft(invoice_no),
            receipt_date_local=ISSUED_AT,
        )

    with ThreadPoolExecutor(max_workers=request_count) as executor:
        results = list(
            executor.map(submit, (f"INV-{index}" for index in range(request_count)))
        )

    assert all(created for _, created in results)
    assert sorted(result.receipt_global_no for result, _ in results) == list(
        range(1, request_count + 1)
    )
    with sessions() as session:
        receipts = session.scalars(
            select(Receipt).where(Receipt.device_id == device.id)
        ).all()
        persisted_device = session.get(Device, device.id)
        fiscal_day = session.scalar(
            select(FiscalDay).where(FiscalDay.device_id == device.id)
        )
        assert len(receipts) == request_count
        assert persisted_device is not None
        assert persisted_device.last_receipt_global_no == request_count
        assert fiscal_day is not None
        assert fiscal_day.last_receipt_counter == request_count


def test_parallel_identical_invoice_requests_replay_one_receipt(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    business, device = _seed(sessions)
    service = ReceiptSubmissionService(sessions)
    request_count = 6
    start = Barrier(request_count)

    def submit() -> tuple[ReceiptSubmissionResult, bool]:
        start.wait(timeout=10)
        return service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=_draft("SAME-INVOICE"),
            receipt_date_local=ISSUED_AT,
        )

    with ThreadPoolExecutor(max_workers=request_count) as executor:
        results = list(executor.map(lambda _: submit(), range(request_count)))

    assert sum(created for _, created in results) == 1
    assert len({result.id for result, _ in results}) == 1
    with sessions() as session:
        assert (
            session.scalar(
                select(Receipt).where(
                    Receipt.business_id == business.id,
                    Receipt.invoice_no == "SAME-INVOICE",
                )
            )
            is not None
        )
        assert (
            len(
                session.scalars(
                    select(Receipt).where(Receipt.device_id == device.id)
                ).all()
            )
            == 1
        )


def test_parallel_worker_claim_and_expired_lease_preserve_head_of_line_order(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    business, device = _seed(sessions)
    service = ReceiptSubmissionService(sessions)
    for invoice_no in ("FIRST", "SECOND"):
        service.submit(
            business_id=business.id,
            device_id=device.id,
            draft=_draft(invoice_no),
            receipt_date_local=ISSUED_AT,
        )

    store = SqlAlchemyReceiptStore(sessions)

    async def claim_twice():
        return await asyncio.gather(
            store.claim_next(device.id),
            store.claim_next(device.id),
        )

    first_claim, other_claim = asyncio.run(claim_twice())
    claimed_jobs = [job for job in (first_claim, other_claim) if job is not None]
    assert len(claimed_jobs) == 1
    first = claimed_jobs[0]
    assert first.receipt_global_no == 1
    assert asyncio.run(store.claim_next(device.id)) is None

    with sessions.begin() as session:
        receipt = session.get(Receipt, first.id)
        assert receipt is not None
        receipt.lease_until = datetime.now(UTC) - timedelta(seconds=1)

    recovered = asyncio.run(store.claim_next(device.id))
    assert recovered is not None
    assert recovered.id == first.id
    assert recovered.claim_token != first.claim_token
    acknowledgement = FdmsAcknowledgement(55, "Green", ())
    asyncio.run(store.mark_accepted(recovered, acknowledgement))

    second = asyncio.run(store.claim_next(device.id))
    assert second is not None
    assert second.receipt_global_no == 2


def test_postgres_business_key_cannot_read_foreign_tenant_resources(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    business, device = _seed(sessions)
    foreign_business, foreign_device = _seed(sessions)
    sibling_device = _seed_device(
        sessions,
        business_id=business.id,
        zimra_device_id=uuid4().int % (2**31 - 1) + 1,
    )
    own_receipt = _submit(
        sessions,
        business=business,
        device=device,
        invoice_no="OWN-RECEIPT",
    )
    sibling_receipt = _submit(
        sessions,
        business=business,
        device=sibling_device,
        invoice_no="SIBLING-RECEIPT",
    )
    foreign_receipt = _submit(
        sessions,
        business=foreign_business,
        device=foreign_device,
        invoice_no="FOREIGN-RECEIPT",
    )
    issued = ApiKeyService(sessions).issue(
        business_id=business.id,
        name="Business integration key",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)

    own_device_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/devices/{device.id}",
    )
    sibling_device_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/devices/{sibling_device.id}",
    )
    foreign_device_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/devices/{foreign_device.id}",
    )
    foreign_receipt_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/receipts/{foreign_receipt.id}",
    )
    listed_devices = _get(app, token=issued.token, path="/api/v1/devices")
    listed_receipts = _get(app, token=issued.token, path="/api/v1/receipts")
    foreign_device_filter = _get(
        app,
        token=issued.token,
        path=f"/api/v1/receipts?device_id={foreign_device.id}",
    )

    assert own_device_response.status_code == 200
    assert sibling_device_response.status_code == 200
    assert foreign_device_response.status_code == 404
    assert foreign_device_response.json()["code"] == "DEVICE_NOT_FOUND"
    assert foreign_receipt_response.status_code == 404
    assert foreign_receipt_response.json()["code"] == "RECEIPT_NOT_FOUND"
    assert {item["id"] for item in listed_devices.json()} == {
        str(device.id),
        str(sibling_device.id),
    }
    assert {item["id"] for item in listed_receipts.json()["items"]} == {
        str(own_receipt.id),
        str(sibling_receipt.id),
    }
    assert foreign_device_filter.status_code == 404


def test_postgres_device_key_cannot_read_sibling_or_foreign_resources(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    business, device = _seed(sessions)
    foreign_business, foreign_device = _seed(sessions)
    sibling_device = _seed_device(
        sessions,
        business_id=business.id,
        zimra_device_id=uuid4().int % (2**31 - 1) + 1,
    )
    own_receipt = _submit(
        sessions,
        business=business,
        device=device,
        invoice_no="DEVICE-OWN-RECEIPT",
    )
    sibling_receipt = _submit(
        sessions,
        business=business,
        device=sibling_device,
        invoice_no="DEVICE-SIBLING-RECEIPT",
    )
    foreign_receipt = _submit(
        sessions,
        business=foreign_business,
        device=foreign_device,
        invoice_no="DEVICE-FOREIGN-RECEIPT",
    )
    issued = ApiKeyService(sessions).issue(
        business_id=business.id,
        name="Device integration key",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)

    own_device_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/devices/{device.id}",
    )
    sibling_device_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/devices/{sibling_device.id}",
    )
    foreign_device_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/devices/{foreign_device.id}",
    )
    own_receipt_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/receipts/{own_receipt.id}",
    )
    sibling_receipt_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/receipts/{sibling_receipt.id}",
    )
    foreign_receipt_response = _get(
        app,
        token=issued.token,
        path=f"/api/v1/receipts/{foreign_receipt.id}",
    )
    listed_devices = _get(app, token=issued.token, path="/api/v1/devices")
    listed_receipts = _get(app, token=issued.token, path="/api/v1/receipts")
    sibling_device_filter = _get(
        app,
        token=issued.token,
        path=f"/api/v1/receipts?device_id={sibling_device.id}",
    )

    assert own_device_response.status_code == 200
    assert sibling_device_response.status_code == 404
    assert sibling_device_response.json()["code"] == "DEVICE_NOT_FOUND"
    assert foreign_device_response.status_code == 404
    assert own_receipt_response.status_code == 200
    assert sibling_receipt_response.status_code == 404
    assert sibling_receipt_response.json()["code"] == "RECEIPT_NOT_FOUND"
    assert foreign_receipt_response.status_code == 404
    assert [item["id"] for item in listed_devices.json()] == [str(device.id)]
    assert [item["id"] for item in listed_receipts.json()["items"]] == [
        str(own_receipt.id)
    ]
    assert sibling_device_filter.status_code == 404


def test_postgres_fiscal_day_reads_enforce_api_key_scope(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    business, device = _seed(sessions)
    foreign_business, foreign_device = _seed(sessions)
    sibling_device = _seed_device(
        sessions,
        business_id=business.id,
        zimra_device_id=uuid4().int % (2**31 - 1) + 1,
    )
    with sessions.begin() as session:
        own_day = session.scalar(
            select(FiscalDay).where(FiscalDay.device_id == device.id)
        )
        sibling_day = session.scalar(
            select(FiscalDay).where(FiscalDay.device_id == sibling_device.id)
        )
        foreign_day = session.scalar(
            select(FiscalDay).where(FiscalDay.device_id == foreign_device.id)
        )
        assert own_day is not None
        assert sibling_day is not None
        assert foreign_day is not None
        session.add(
            FiscalDayCounter(
                fiscal_day_id=own_day.id,
                counter_type="SaleByTax",
                currency="USD",
                tax_id=1,
                tax_percent=None,
                money_type=None,
                value=Decimal("3.00"),
            )
        )
        own_day_id = own_day.id
        sibling_day_id = sibling_day.id
        foreign_day_id = foreign_day.id

    keys = ApiKeyService(sessions)
    business_key = keys.issue(
        business_id=business.id,
        name="Business fiscal-day key",
        scope=ApiKeyScope.BUSINESS,
    )
    device_key = keys.issue(
        business_id=business.id,
        name="Device fiscal-day key",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)

    business_summary = asyncio.run(
        _request(
            app,
            token=business_key.token,
            path=f"/api/v1/devices/{device.id}/fiscal-day",
        )
    )
    business_sibling_summary = asyncio.run(
        _request(
            app,
            token=business_key.token,
            path=f"/api/v1/devices/{sibling_device.id}/fiscal-day",
        )
    )
    business_foreign_summary = asyncio.run(
        _request(
            app,
            token=business_key.token,
            path=f"/api/v1/devices/{foreign_device.id}/fiscal-day",
        )
    )
    business_foreign_counters = asyncio.run(
        _request(
            app,
            token=business_key.token,
            path=f"/api/v1/fiscal-days/{foreign_day_id}/counters",
        )
    )
    business_history = asyncio.run(
        _request(
            app,
            token=business_key.token,
            path=f"/api/v1/fiscal-days?device_id={device.id}",
        )
    )
    business_device_history = asyncio.run(
        _request(
            app,
            token=business_key.token,
            path=f"/api/v1/devices/{device.id}/fiscal-days",
        )
    )
    business_foreign_history = asyncio.run(
        _request(
            app,
            token=business_key.token,
            path=f"/api/v1/fiscal-days?device_id={foreign_device.id}",
        )
    )
    device_counters = asyncio.run(
        _request(
            app,
            token=device_key.token,
            path=f"/api/v1/fiscal-days/{own_day_id}/counters",
        )
    )
    device_sibling_summary = asyncio.run(
        _request(
            app,
            token=device_key.token,
            path=f"/api/v1/devices/{sibling_device.id}/fiscal-day",
        )
    )
    device_sibling_counters = asyncio.run(
        _request(
            app,
            token=device_key.token,
            path=f"/api/v1/fiscal-days/{sibling_day_id}/counters",
        )
    )
    device_history = asyncio.run(
        _request(
            app,
            token=device_key.token,
            path="/api/v1/fiscal-days",
        )
    )
    device_sibling_history = asyncio.run(
        _request(
            app,
            token=device_key.token,
            path=f"/api/v1/devices/{sibling_device.id}/fiscal-days",
        )
    )

    assert business_summary.status_code == 200
    assert business_summary.json()["counters_provisional"] is True
    assert business_sibling_summary.status_code == 200
    assert business_foreign_summary.status_code == 404
    assert business_foreign_counters.status_code == 404
    assert [item["device_id"] for item in business_history.json()["items"]] == [
        str(device.id)
    ]
    assert [item["device_id"] for item in business_device_history.json()["items"]] == [
        str(device.id)
    ]
    assert business_foreign_history.status_code == 404
    assert device_counters.status_code == 200
    assert device_counters.json()["items"][0]["value"] == "3.00"
    assert device_sibling_summary.status_code == 404
    assert device_sibling_counters.status_code == 404
    assert [item["device_id"] for item in device_history.json()["items"]] == [
        str(device.id)
    ]
    assert device_sibling_history.status_code == 404


def test_postgres_alerts_are_scoped_and_concurrent_acknowledgements_are_idempotent(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    business, device = _seed(sessions)
    foreign_business, foreign_device = _seed(sessions)
    sibling_device = _seed_device(
        sessions,
        business_id=business.id,
        zimra_device_id=uuid4().int % (2**31 - 1) + 1,
    )
    with sessions.begin() as session:
        own_alert = Alert(
            device_id=device.id,
            type="ping_failed",
            severity="Warning",
            status="open",
            details={"recommended_action": "Check connectivity"},
        )
        sibling_alert = Alert(
            device_id=sibling_device.id,
            type="queue_behind",
            severity="Critical",
            status="open",
        )
        foreign_alert = Alert(
            device_id=foreign_device.id,
            type="ping_failed",
            severity="Info",
            status="open",
        )
        session.add_all((own_alert, sibling_alert, foreign_alert))
        session.flush()
        own_alert_id = own_alert.id
        sibling_alert_id = sibling_alert.id
        foreign_alert_id = foreign_alert.id

    keys = ApiKeyService(sessions)
    business_key = keys.issue(
        business_id=business.id,
        name="Business alert key",
        scope=ApiKeyScope.BUSINESS,
    )
    device_key = keys.issue(
        business_id=business.id,
        name="Device alert key",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)
    business_alerts = _get(app, token=business_key.token, path="/api/v1/alerts")
    device_alerts = _get(app, token=device_key.token, path="/api/v1/alerts")
    foreign_filter = _get(
        app,
        token=business_key.token,
        path=f"/api/v1/alerts?device_id={foreign_device.id}",
    )
    sibling_filter = _get(
        app,
        token=device_key.token,
        path=f"/api/v1/alerts?device_id={sibling_device.id}",
    )
    foreign_action = asyncio.run(
        _post_request(
            app,
            token=business_key.token,
            path=f"/api/v1/alerts/{foreign_alert_id}/acknowledge",
        )
    )

    async def acknowledge_concurrently():
        return await asyncio.gather(
            _post_request(
                app,
                token=device_key.token,
                path=f"/api/v1/alerts/{own_alert_id}/acknowledge",
            ),
            _post_request(
                app,
                token=device_key.token,
                path=f"/api/v1/alerts/{own_alert_id}/acknowledge",
            ),
        )

    first_ack, second_ack = asyncio.run(acknowledge_concurrently())
    resolved = asyncio.run(
        _post_request(
            app,
            token=business_key.token,
            path=f"/api/v1/alerts/{own_alert_id}/resolve",
        )
    )

    assert {item["id"] for item in business_alerts.json()["items"]} == {
        str(own_alert_id),
        str(sibling_alert_id),
    }
    assert [item["id"] for item in device_alerts.json()["items"]] == [str(own_alert_id)]
    assert foreign_filter.status_code == 404
    assert sibling_filter.status_code == 404
    assert foreign_action.status_code == 404
    assert first_ack.status_code == 200
    assert second_ack.status_code == 200
    assert first_ack.json()["status"] == "acknowledged"
    assert first_ack.json()["acknowledged_at"] == second_ack.json()["acknowledged_at"]
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"


def test_postgres_alert_reconciliation_is_concurrent_and_idempotent(
    postgres_database: tuple[sessionmaker[Session], Engine],
) -> None:
    sessions, _ = postgres_database
    _, device = _seed(sessions)
    with sessions.begin() as session:
        stored_device = session.get(Device, device.id)
        assert stored_device is not None
        stored_device.status = "blocked"

    service = AlertGenerationService(sessions)
    request_count = 5
    start = Barrier(request_count)

    def reconcile() -> tuple[UUID, ...]:
        start.wait()
        return service.reconcile_device(device.id).created_alert_ids

    with ThreadPoolExecutor(max_workers=request_count) as executor:
        created_ids = list(executor.map(lambda _: reconcile(), range(request_count)))

    assert sum(map(len, created_ids)) == 1
    with sessions() as session:
        alerts = session.scalars(
            select(Alert).where(
                Alert.device_id == device.id,
                Alert.type == "device_blocked",
                Alert.status == "open",
            )
        ).all()
    assert len(alerts) == 1

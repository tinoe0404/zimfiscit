import asyncio
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

import httpx
import jwt
import pytest
from fastapi import FastAPI
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import zimfiscit.api as api
from zimfiscit.accounts import AccountService
from zimfiscit.api_keys import ApiKeyScope, ApiKeyService
from zimfiscit.app import create_app, create_app_from_env
from zimfiscit.config import Settings
from zimfiscit.models import (
    Account,
    Alert,
    Base,
    Business,
    Device,
    DeviceTax,
    FiscalDay,
    FiscalDayCounter,
    Receipt,
    ReceiptLine,
    ReceiptPayment,
    ReceiptTax,
)


async def _get(
    app: FastAPI,
    *,
    authorization: str | None = None,
    path: str = "/api/v1/business",
) -> httpx.Response:
    headers = {"Authorization": authorization} if authorization is not None else {}
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        return await client.get(path, headers=headers)


async def _post(
    app: FastAPI,
    *,
    authorization: str,
    path: str,
    body: dict[str, object],
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        return await client.post(
            path,
            headers={"Authorization": authorization},
            json=body,
        )


def _dashboard_account(sessions: sessionmaker[Session], business_id: UUID) -> UUID:
    with sessions.begin() as session:
        account = Account(
            email="dashboard@example.com",
            password_hash="unused",
            business_id=business_id,
        )
        session.add(account)
        session.flush()
        return account.id


async def _get_with_lifespan(
    app: FastAPI,
    *,
    authorization: str,
) -> httpx.Response:
    async with app.router.lifespan_context(app):
        return await _get(app, authorization=authorization)


def _setup() -> tuple[sessionmaker[Session], Business, Business, Device, ApiKeyService]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        business = Business(
            name="Example Ltd",
            tin="1234567890",
            vat_number="123456789",
        )
        other_business = Business(name="Other Ltd", tin="9876543210")
        session.add_all((business, other_business))
        session.flush()
        device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=321,
            serial_no="SN-1",
            model_name="Model",
            model_version="1",
            status="active",
            branch_name="Harare counter",
        )
        session.add(device)
        session.flush()
    return sessions, business, other_business, device, ApiKeyService(sessions)


def _receipt_setup() -> tuple[
    sessionmaker[Session],
    Business,
    Business,
    Device,
    FiscalDay,
    ApiKeyService,
]:
    sessions, business, other_business, device, keys = _setup()
    with sessions.begin() as session:
        fiscal_day = FiscalDay(
            device_id=device.id,
            fiscal_day_no=7,
            status="Opened",
        )
        session.add_all(
            [
                fiscal_day,
                DeviceTax(
                    device_id=device.id,
                    tax_id=1,
                    tax_name="Exempt",
                    tax_percent=None,
                    valid_from=date(2020, 1, 1),
                ),
            ]
        )
        session.flush()
    return sessions, business, other_business, device, fiscal_day, keys


def _receipt_request(invoice_no: str = "INV-API") -> dict[str, object]:
    return {
        "type": "FiscalInvoice",
        "invoice_no": invoice_no,
        "currency": "USD",
        "prices_include_tax": True,
        "lines": [
            {
                "type": "Sale",
                "hs_code": "30049099",
                "name": "Product",
                "quantity": "1",
                "unit_price": "6.00",
                "total": "6.00",
                "tax_id": 1,
            }
        ],
        "taxes": [
            {
                "tax_id": 1,
                "tax_amount": "0.00",
                "sales_amount_with_tax": "6.00",
            }
        ],
        "payments": [{"method": "Cash", "amount": "6.00"}],
        "buyer": {
            "register_name": "Customer Ltd",
            "trade_name": "Customer Store",
            "tin": "9876543210",
            "vat_number": "123456789",
            "address": {
                "province": "Harare",
                "city": "Harare",
                "street": "Example Street",
                "house_no": "12",
            },
            "contacts": {"email": "buyer@example.com", "phone": "+263000000"},
        },
    }


def _add_receipt(
    sessions: sessionmaker[Session],
    *,
    business_id: UUID,
    device_id: UUID,
    fiscal_day_id: UUID,
    invoice_no: str,
    global_no: int,
    created_at: datetime,
    status: str = "queued",
    validation_color: str | None = None,
) -> Receipt:
    with sessions.begin() as session:
        receipt = Receipt(
            business_id=business_id,
            device_id=device_id,
            fiscal_day_id=fiscal_day_id,
            receipt_global_no=global_no,
            receipt_counter=global_no,
            invoice_no=invoice_no,
            receipt_type="FiscalInvoice",
            currency="USD",
            receipt_total=Decimal("6.00"),
            request_hash=bytes(32),
            request_payload={},
            status=status,
            fdms_receipt_id=global_no if status == "accepted" else None,
            receipt_date_local=datetime(2026, 12, 5, 10),
            lines_tax_inclusive=True,
            print_form="Receipt48",
            validation_color=validation_color,
            created_at=created_at,
        )
        session.add(receipt)
        session.flush()
        return receipt


def _add_alert(
    sessions: sessionmaker[Session],
    *,
    device_id: UUID,
    alert_type: str,
    status: str = "open",
    severity: str = "Warning",
    opened_at: datetime | None = None,
    acknowledged_at: datetime | None = None,
    resolved_at: datetime | None = None,
    details: dict[str, object] | None = None,
) -> Alert:
    with sessions.begin() as session:
        alert = Alert(
            device_id=device_id,
            type=alert_type,
            severity=severity,
            status=status,
            opened_at=opened_at or datetime.now(UTC),
            acknowledged_at=acknowledged_at,
            resolved_at=resolved_at,
            details=details,
        )
        session.add(alert)
        session.flush()
        return alert


def test_receipt_list_paginates_and_applies_status_filters() -> None:
    sessions, business, _, device, fiscal_day, keys = _receipt_setup()
    created = [datetime(2026, 12, 5, 10, minute, tzinfo=UTC) for minute in (0, 1, 2)]
    receipts = [
        _add_receipt(
            sessions,
            business_id=business.id,
            device_id=device.id,
            fiscal_day_id=fiscal_day.id,
            invoice_no=f"INV-{number}",
            global_no=number,
            created_at=timestamp,
            status="accepted" if number == 2 else "queued",
            validation_color="Green" if number == 2 else None,
        )
        for number, timestamp in enumerate(created, start=1)
    ]
    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"

    first_page = asyncio.run(
        _get(app, authorization=auth, path="/api/v1/receipts?limit=2")
    )
    cursor = first_page.json()["next_cursor"]
    second_page = asyncio.run(
        _get(app, authorization=auth, path=f"/api/v1/receipts?limit=2&cursor={cursor}")
    )
    accepted = asyncio.run(
        _get(app, authorization=auth, path="/api/v1/receipts?status=accepted")
    )
    invalid_cursor = asyncio.run(
        _get(
            app,
            authorization=auth,
            path="/api/v1/receipts?cursor=not-a-valid-cursor",
        )
    )

    assert first_page.status_code == 200
    assert [item["id"] for item in first_page.json()["items"]] == [
        str(receipts[2].id),
        str(receipts[1].id),
    ]
    assert cursor
    assert [item["id"] for item in second_page.json()["items"]] == [str(receipts[0].id)]
    assert second_page.json()["next_cursor"] is None
    assert [item["id"] for item in accepted.json()["items"]] == [str(receipts[1].id)]
    assert invalid_cursor.status_code == 400
    assert invalid_cursor.json()["code"] == "INVALID_CURSOR"


def test_receipt_create_queues_once_and_replays_implicit_date_idempotently(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sessions, business, _, device, _, keys = _receipt_setup()
    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"
    body = _receipt_request()
    receipt_dates = iter((datetime(2026, 12, 5, 10), datetime(2026, 12, 5, 10, 1)))
    monkeypatch.setattr(api, "_receipt_date", lambda _: next(receipt_dates))

    created = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/receipts",
            body=body,
        )
    )
    replay = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/receipts",
            body=body,
        )
    )
    listed = asyncio.run(_get(app, authorization=auth, path="/api/v1/receipts"))

    assert created.status_code == 202
    assert created.json()["status"] == "queued"
    assert replay.status_code == 202
    assert replay.json()["id"] == created.json()["id"]
    assert replay.json()["receipt_global_no"] == 1
    assert replay.json()["buyer"]["trade_name"] == "Customer Store"
    assert replay.json()["buyer"]["address"]["house_no"] == "12"
    assert len(listed.json()["items"]) == 1


def test_receipt_create_derives_zero_tax_when_taxes_are_omitted() -> None:
    sessions, business, _, device, _, keys = _receipt_setup()
    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"
    body = _receipt_request("INV-NO-TAX")
    body.pop("taxes")

    created = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/receipts",
            body=body,
        )
    )

    assert created.status_code == 202
    payload = created.json()
    assert payload["status"] == "queued"
    assert payload["total"] == "6.00"
    assert payload["taxes"] == [
        {
            "tax_id": 1,
            "tax_code": None,
            "tax_percent": None,
            "tax_amount": "0.00",
            "sales_amount_with_tax": "6.00",
        }
    ]


def test_receipt_create_rejects_float_amounts_and_tax_mismatches() -> None:
    sessions, business, _, device, _, keys = _receipt_setup()
    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"
    floating_amount = _receipt_request("INV-FLOAT")
    floating_amount["payments"] = [{"method": "Cash", "amount": 6.0}]
    bad_tax = _receipt_request("INV-TAX")
    bad_tax["taxes"] = [
        {
            "tax_id": 1,
            "tax_code": "A",
            "tax_amount": "0.00",
            "sales_amount_with_tax": "6.00",
        }
    ]

    float_response = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/receipts",
            body=floating_amount,
        )
    )
    tax_response = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/receipts",
            body=bad_tax,
        )
    )
    receipts = asyncio.run(_get(app, authorization=auth, path="/api/v1/receipts"))

    assert float_response.status_code == 400
    assert float_response.json()["code"] == "REQUEST_VALIDATION_ERROR"
    assert tax_response.status_code == 422
    assert tax_response.json()["code"] == "TAX_CONFIGURATION_MISMATCH"
    assert receipts.json()["items"] == []


def test_receipt_create_conflict_and_device_key_scope_are_enforced() -> None:
    sessions, business, _, device, _, keys = _receipt_setup()
    issued = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"
    body = _receipt_request()

    created = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/receipts",
            body=body,
        )
    )
    different_body = _receipt_request()
    different_body["invoice_no"] = "INV-API"
    different_body["payments"] = [{"method": "Cash", "amount": "7.00"}]
    different_body["lines"] = [
        {
            "type": "Sale",
            "hs_code": "30049099",
            "name": "Product",
            "quantity": "1",
            "unit_price": "7.00",
            "total": "7.00",
            "tax_id": 1,
        }
    ]
    different_body["taxes"] = [
        {
            "tax_id": 1,
            "tax_amount": "0.00",
            "sales_amount_with_tax": "7.00",
        }
    ]
    conflict = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/receipts",
            body=different_body,
        )
    )
    wrong_device = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{uuid4()}/receipts",
            body=_receipt_request("INV-WRONG-DEVICE"),
        )
    )

    assert created.status_code == 202
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "INVOICE_NUMBER_CONFLICT"
    assert wrong_device.status_code == 404


def test_receipt_detail_returns_normalized_children_and_fdms_result() -> None:
    sessions, business, _, device, fiscal_day, keys = _receipt_setup()
    receipt = _add_receipt(
        sessions,
        business_id=business.id,
        device_id=device.id,
        fiscal_day_id=fiscal_day.id,
        invoice_no="INV-DETAIL",
        global_no=1,
        created_at=datetime(2026, 12, 5, 10, tzinfo=UTC),
        status="accepted",
        validation_color="Green",
    )
    with sessions.begin() as session:
        session.add_all(
            [
                ReceiptLine(
                    receipt_id=receipt.id,
                    line_no=1,
                    line_type="Sale",
                    name="Product",
                    price=Decimal("6.00"),
                    quantity=Decimal("1"),
                    line_total=Decimal("6.00"),
                    tax_id=1,
                ),
                ReceiptTax(
                    receipt_id=receipt.id,
                    tax_id=1,
                    tax_amount=Decimal("0.00"),
                    sales_amount_with_tax=Decimal("6.00"),
                ),
                ReceiptPayment(
                    receipt_id=receipt.id,
                    money_type="Cash",
                    payment_amount=Decimal("6.00"),
                ),
            ]
        )
    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )

    response = asyncio.run(
        _get(
            create_app(session_factory=sessions),
            authorization=f"Bearer {issued.token}",
            path=f"/api/v1/receipts/{receipt.id}",
        )
    )

    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "accepted"
    assert body["fiscal_day_no"] == 7
    assert body["total"] == "6.00"
    assert body["lines"] == [
        {
            "line_no": 1,
            "type": "Sale",
            "hs_code": None,
            "name": "Product",
            "price": "6.000000",
            "quantity": "1.000000",
            "total": "6.00",
            "tax_code": None,
            "tax_percent": None,
            "tax_id": 1,
        }
    ]
    assert body["taxes"][0]["sales_amount_with_tax"] == "6.00"
    assert body["payments"] == [{"method": "Cash", "amount": "6.00"}]
    assert body["fdms"]["receipt_id"] == 1
    assert "device_signature" not in body


def test_receipt_reads_are_scoped_to_business_and_device() -> None:
    sessions, business, other_business, device, fiscal_day, keys = _receipt_setup()
    own_receipt = _add_receipt(
        sessions,
        business_id=business.id,
        device_id=device.id,
        fiscal_day_id=fiscal_day.id,
        invoice_no="INV-OWN",
        global_no=1,
        created_at=datetime(2026, 12, 5, 10, tzinfo=UTC),
    )
    with sessions.begin() as session:
        foreign_device = Device(
            business_id=other_business.id,
            environment="test",
            zimra_device_id=456,
            serial_no="SN-FOREIGN",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add(foreign_device)
        session.flush()
        foreign_day = FiscalDay(
            device_id=foreign_device.id,
            fiscal_day_no=1,
            status="Opened",
        )
        session.add(foreign_day)
        session.flush()
        foreign_device_id = foreign_device.id
        foreign_day_id = foreign_day.id
    foreign_receipt = _add_receipt(
        sessions,
        business_id=other_business.id,
        device_id=foreign_device_id,
        fiscal_day_id=foreign_day_id,
        invoice_no="INV-FOREIGN",
        global_no=1,
        created_at=datetime(2026, 12, 5, 11, tzinfo=UTC),
    )
    issued = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"

    listed = asyncio.run(_get(app, authorization=auth, path="/api/v1/receipts"))
    own_detail = asyncio.run(
        _get(app, authorization=auth, path=f"/api/v1/receipts/{own_receipt.id}")
    )
    foreign_detail = asyncio.run(
        _get(app, authorization=auth, path=f"/api/v1/receipts/{foreign_receipt.id}")
    )
    foreign_device_filter = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/receipts?device_id={foreign_device_id}",
        )
    )

    assert [item["id"] for item in listed.json()["items"]] == [str(own_receipt.id)]
    assert own_detail.status_code == 200
    assert foreign_detail.status_code == 404
    assert foreign_detail.json()["code"] == "RECEIPT_NOT_FOUND"
    assert foreign_device_filter.status_code == 404


def test_business_endpoint_uses_authenticated_business_not_request_id() -> None:
    sessions, business, other_business, _, keys = _setup()
    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )

    response = asyncio.run(
        _get(
            create_app(session_factory=sessions),
            authorization=f"Bearer {issued.token}",
            path=f"/api/v1/business?business_id={other_business.id}",
        )
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(business.id),
        "name": "Example Ltd",
        "tin": "1234567890",
        "vat_number": "123456789",
    }


def test_device_routes_scope_listing_and_detail_to_the_api_key_business() -> None:
    sessions, business, other_business, device, keys = _setup()
    with sessions.begin() as session:
        same_business_device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=322,
            serial_no="SN-2",
            model_name="Model",
            model_version="1",
            status="blocked",
        )
        foreign_device = Device(
            business_id=other_business.id,
            environment="test",
            zimra_device_id=323,
            serial_no="SN-3",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add_all((same_business_device, foreign_device))
        session.flush()
        same_business_device_id = same_business_device.id
        foreign_device_id = foreign_device.id

    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"

    listed = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/devices?business_id={other_business.id}",
        )
    )
    detail = asyncio.run(
        _get(app, authorization=auth, path=f"/api/v1/devices/{device.id}")
    )
    foreign_detail = asyncio.run(
        _get(app, authorization=auth, path=f"/api/v1/devices/{foreign_device_id}")
    )

    assert listed.status_code == 200
    assert {item["id"] for item in listed.json()} == {
        str(device.id),
        str(same_business_device_id),
    }
    assert detail.status_code == 200
    assert detail.json()["branch_name"] == "Harare counter"
    assert foreign_detail.status_code == 404
    assert foreign_detail.json()["code"] == "DEVICE_NOT_FOUND"


def test_device_scoped_key_sees_only_its_device_and_filters_apply() -> None:
    sessions, business, _, device, keys = _setup()
    with sessions.begin() as session:
        other_device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=322,
            serial_no="SN-2",
            model_name="Model",
            model_version="1",
            status="blocked",
        )
        session.add(other_device)
        session.flush()
        other_device_id = other_device.id

    issued = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"

    own_devices = asyncio.run(_get(app, authorization=auth, path="/api/v1/devices"))
    other_device_response = asyncio.run(
        _get(app, authorization=auth, path=f"/api/v1/devices/{other_device_id}")
    )
    blocked_devices = asyncio.run(
        _get(app, authorization=auth, path="/api/v1/devices?status=blocked")
    )
    matching_devices = asyncio.run(
        _get(app, authorization=auth, path="/api/v1/devices?q=Harare")
    )
    invalid_status = asyncio.run(
        _get(app, authorization=auth, path="/api/v1/devices?status=unknown")
    )

    assert [item["id"] for item in own_devices.json()] == [str(device.id)]
    assert other_device_response.status_code == 404
    assert blocked_devices.json() == []
    assert [item["id"] for item in matching_devices.json()] == [str(device.id)]
    assert invalid_status.status_code == 400
    assert invalid_status.json()["field"] == "query.status"


def test_fiscal_day_summary_and_counters_are_read_only_provisional_views() -> None:
    sessions, business, _, device, fiscal_day, keys = _receipt_setup()
    opened_at = datetime.now(ZoneInfo("Africa/Harare")).replace(tzinfo=None)
    with sessions.begin() as session:
        day = session.get(FiscalDay, fiscal_day.id)
        stored_device = session.get(Device, device.id)
        assert day is not None
        assert stored_device is not None
        day.opened_at_local = opened_at - timedelta(hours=1)
        stored_device.day_max_hrs = 24
        session.add_all(
            [
                FiscalDayCounter(
                    fiscal_day_id=day.id,
                    counter_type="SaleByTax",
                    currency="USD",
                    tax_id=1,
                    tax_percent=None,
                    money_type=None,
                    value=Decimal("18.00"),
                ),
                FiscalDayCounter(
                    fiscal_day_id=day.id,
                    counter_type="BalanceByMoneyType",
                    currency="USD",
                    tax_id=None,
                    tax_percent=None,
                    money_type="Cash",
                    value=Decimal("18.00"),
                ),
            ]
        )

    for number, (color, status) in enumerate(
        (("Green", "accepted"), ("Red", "failed"), ("Grey", "queued")),
        start=1,
    ):
        _add_receipt(
            sessions,
            business_id=business.id,
            device_id=device.id,
            fiscal_day_id=fiscal_day.id,
            invoice_no=f"INV-FISCAL-DAY-{number}",
            global_no=number,
            created_at=datetime(2026, 12, 5, 10, number, tzinfo=UTC),
            status=status,
            validation_color=color,
        )

    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"

    summary = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/devices/{device.id}/fiscal-day",
        )
    )
    counters = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/fiscal-days/{fiscal_day.id}/counters",
        )
    )

    assert summary.status_code == 200
    summary_body = summary.json()
    assert summary_body["id"] == str(fiscal_day.id)
    assert summary_body["fiscal_day_no"] == 7
    assert summary_body["status"] == "Opened"
    assert summary_body["receipt_count"] == 3
    assert summary_body["red_receipt_count"] == 1
    assert summary_body["grey_receipt_count"] == 1
    assert 22.9 <= summary_body["hours_left"] <= 23
    assert summary_body["counters_provisional"] is True

    assert counters.status_code == 200
    counters_body = counters.json()
    assert counters_body["fiscal_day_id"] == str(fiscal_day.id)
    assert counters_body["counters_provisional"] is True
    assert {
        (item["counter_type"], item["money_type"]): item["value"]
        for item in counters_body["items"]
    } == {
        ("SaleByTax", None): "18.00",
        ("BalanceByMoneyType", "Cash"): "18.00",
    }


def test_fiscal_day_reads_enforce_business_and_device_key_scope() -> None:
    sessions, business, other_business, device, fiscal_day, keys = _receipt_setup()
    with sessions.begin() as session:
        sibling_device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=322,
            serial_no="SN-SIBLING",
            model_name="Model",
            model_version="1",
            status="active",
        )
        foreign_device = Device(
            business_id=other_business.id,
            environment="test",
            zimra_device_id=456,
            serial_no="SN-FOREIGN",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add_all((sibling_device, foreign_device))
        session.flush()
        sibling_day = FiscalDay(
            device_id=sibling_device.id,
            fiscal_day_no=1,
            status="Opened",
        )
        foreign_day = FiscalDay(
            device_id=foreign_device.id,
            fiscal_day_no=1,
            status="Opened",
        )
        session.add_all((sibling_day, foreign_day))
        session.flush()
        sibling_device_id = sibling_device.id
        sibling_day_id = sibling_day.id
        foreign_device_id = foreign_device.id
        foreign_day_id = foreign_day.id

    business_key = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    device_key = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)

    business_sibling_day = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {business_key.token}",
            path=f"/api/v1/devices/{sibling_device_id}/fiscal-day",
        )
    )
    business_foreign_day = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {business_key.token}",
            path=f"/api/v1/fiscal-days/{foreign_day_id}/counters",
        )
    )
    device_sibling_day = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path=f"/api/v1/devices/{sibling_device_id}/fiscal-day",
        )
    )
    device_foreign_day = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path=f"/api/v1/devices/{foreign_device_id}/fiscal-day",
        )
    )
    device_own_counters = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path=f"/api/v1/fiscal-days/{fiscal_day.id}/counters",
        )
    )
    device_sibling_counters = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path=f"/api/v1/fiscal-days/{sibling_day_id}/counters",
        )
    )

    assert business_sibling_day.status_code == 200
    assert business_foreign_day.status_code == 404
    assert business_foreign_day.json()["code"] == "FISCAL_DAY_NOT_FOUND"
    assert device_sibling_day.status_code == 404
    assert device_sibling_day.json()["code"] == "DEVICE_NOT_FOUND"
    assert device_foreign_day.status_code == 404
    assert device_own_counters.status_code == 200
    assert device_own_counters.json()["items"] == []
    assert device_sibling_counters.status_code == 404


def test_fiscal_day_history_filters_paginates_and_enforces_scope() -> None:
    sessions, business, other_business, device, fiscal_day, keys = _receipt_setup()
    with sessions.begin() as session:
        opened_day = session.get(FiscalDay, fiscal_day.id)
        assert opened_day is not None
        opened_day.created_at = datetime(2026, 12, 4, 10, tzinfo=UTC)
        closed_day = FiscalDay(
            device_id=device.id,
            fiscal_day_no=8,
            status="Closed",
            created_at=datetime(2026, 12, 5, 10, tzinfo=UTC),
        )
        sibling_device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=322,
            serial_no="SN-HISTORY-SIBLING",
            model_name="Model",
            model_version="1",
            status="active",
        )
        foreign_device = Device(
            business_id=other_business.id,
            environment="test",
            zimra_device_id=456,
            serial_no="SN-HISTORY-FOREIGN",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add_all((closed_day, sibling_device, foreign_device))
        session.flush()
        sibling_day = FiscalDay(
            device_id=sibling_device.id,
            fiscal_day_no=1,
            status="Opened",
        )
        foreign_day = FiscalDay(
            device_id=foreign_device.id,
            fiscal_day_no=1,
            status="Opened",
        )
        session.add_all((sibling_day, foreign_day))
        session.flush()
        sibling_device_id = sibling_device.id
        foreign_device_id = foreign_device.id

    business_key = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    device_key = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {business_key.token}"

    first_page = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/fiscal-days?device_id={device.id}&limit=1",
        )
    )
    cursor = first_page.json()["next_cursor"]
    second_page = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=(f"/api/v1/devices/{device.id}/fiscal-days?limit=1&cursor={cursor}"),
        )
    )
    closed_days = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/fiscal-days?device_id={device.id}&status=Closed",
        )
    )
    account_history = asyncio.run(
        _get(app, authorization=auth, path="/api/v1/fiscal-days")
    )
    foreign_filter = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/fiscal-days?device_id={foreign_device_id}",
        )
    )
    device_history = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path="/api/v1/fiscal-days",
        )
    )
    sibling_history = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path=f"/api/v1/devices/{sibling_device_id}/fiscal-days",
        )
    )

    assert first_page.status_code == 200
    assert first_page.json()["items"][0]["fiscal_day_no"] == 8
    assert cursor
    assert second_page.status_code == 200
    assert [item["fiscal_day_no"] for item in second_page.json()["items"]] == [7]
    assert second_page.json()["next_cursor"] is None
    assert [item["fiscal_day_no"] for item in closed_days.json()["items"]] == [8]
    assert {item["device_id"] for item in account_history.json()["items"]} == {
        str(device.id),
        str(sibling_device_id),
    }
    assert foreign_filter.status_code == 404
    assert {item["device_id"] for item in device_history.json()["items"]} == {
        str(device.id)
    }
    assert sibling_history.status_code == 404


def test_alert_list_filters_paginates_and_enforces_tenant_scope() -> None:
    sessions, business, other_business, device, keys = _setup()
    with sessions.begin() as session:
        sibling_device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=322,
            serial_no="SN-ALERT-SIBLING",
            model_name="Model",
            model_version="1",
            status="active",
        )
        foreign_device = Device(
            business_id=other_business.id,
            environment="test",
            zimra_device_id=323,
            serial_no="SN-ALERT-FOREIGN",
            model_name="Model",
            model_version="1",
            status="active",
        )
        session.add_all((sibling_device, foreign_device))
        session.flush()
        sibling_device_id = sibling_device.id
        foreign_device_id = foreign_device.id

    older_alert = _add_alert(
        sessions,
        device_id=device.id,
        alert_type="ping_failed",
        opened_at=datetime(2026, 12, 5, 8, tzinfo=UTC),
        details={"recommended_action": "Check connectivity"},
    )
    newer_alert = _add_alert(
        sessions,
        device_id=device.id,
        alert_type="certificate_expiring",
        opened_at=datetime(2026, 12, 5, 9, tzinfo=UTC),
    )
    resolved_alert = _add_alert(
        sessions,
        device_id=device.id,
        alert_type="day_too_long",
        status="resolved",
        severity="Critical",
        opened_at=datetime(2026, 12, 5, 10, tzinfo=UTC),
        resolved_at=datetime(2026, 12, 5, 11, tzinfo=UTC),
    )
    sibling_alert = _add_alert(
        sessions,
        device_id=sibling_device_id,
        alert_type="queue_behind",
    )
    foreign_alert = _add_alert(
        sessions,
        device_id=foreign_device_id,
        alert_type="ping_failed",
    )
    business_key = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    device_key = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {business_key.token}"

    first_page = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/alerts?device_id={device.id}&limit=2",
        )
    )
    cursor = first_page.json()["next_cursor"]
    second_page = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/alerts?device_id={device.id}&limit=2&cursor={cursor}",
        )
    )
    filtered = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/alerts?status=open&device_id={device.id}&type=ping_failed",
        )
    )
    account_alerts = asyncio.run(_get(app, authorization=auth, path="/api/v1/alerts"))
    foreign_filter = asyncio.run(
        _get(
            app,
            authorization=auth,
            path=f"/api/v1/alerts?device_id={foreign_device_id}",
        )
    )
    foreign_action = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/alerts/{foreign_alert.id}/acknowledge",
            body={},
        )
    )
    device_alerts = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path="/api/v1/alerts",
        )
    )
    device_sibling_filter = asyncio.run(
        _get(
            app,
            authorization=f"Bearer {device_key.token}",
            path=f"/api/v1/alerts?device_id={sibling_device_id}",
        )
    )

    assert first_page.status_code == 200
    assert [item["id"] for item in first_page.json()["items"]] == [
        str(resolved_alert.id),
        str(newer_alert.id),
    ]
    assert cursor
    assert [item["id"] for item in second_page.json()["items"]] == [str(older_alert.id)]
    assert second_page.json()["next_cursor"] is None
    assert [item["id"] for item in filtered.json()["items"]] == [str(older_alert.id)]
    assert filtered.json()["items"][0]["details"] == {
        "recommended_action": "Check connectivity"
    }
    assert {item["id"] for item in account_alerts.json()["items"]} == {
        str(older_alert.id),
        str(newer_alert.id),
        str(resolved_alert.id),
        str(sibling_alert.id),
    }
    assert foreign_filter.status_code == 404
    assert foreign_action.status_code == 404
    assert foreign_action.json()["code"] == "ALERT_NOT_FOUND"
    assert {item["device_id"] for item in device_alerts.json()["items"]} == {
        str(device.id)
    }
    assert device_sibling_filter.status_code == 404


def test_alert_acknowledge_and_resolve_transitions_are_idempotent() -> None:
    sessions, business, _, device, keys = _setup()
    alert = _add_alert(
        sessions,
        device_id=device.id,
        alert_type="ping_failed",
    )
    open_alert = _add_alert(
        sessions,
        device_id=device.id,
        alert_type="day_too_long",
    )
    issued = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {issued.token}"

    acknowledged = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/alerts/{alert.id}/acknowledge",
            body={},
        )
    )
    acknowledged_again = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/alerts/{alert.id}/acknowledge",
            body={},
        )
    )
    resolved = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/alerts/{alert.id}/resolve",
            body={},
        )
    )
    resolved_again = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/alerts/{alert.id}/resolve",
            body={},
        )
    )
    acknowledge_resolved = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/alerts/{alert.id}/acknowledge",
            body={},
        )
    )
    resolve_open = asyncio.run(
        _post(
            app,
            authorization=auth,
            path=f"/api/v1/alerts/{open_alert.id}/resolve",
            body={},
        )
    )

    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"
    assert acknowledged.json()["acknowledged_at"]
    assert (
        acknowledged_again.json()["acknowledged_at"]
        == acknowledged.json()["acknowledged_at"]
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_at"]
    assert resolved_again.json()["resolved_at"] == resolved.json()["resolved_at"]
    assert acknowledge_resolved.status_code == 409
    assert acknowledge_resolved.json()["code"] == "ALERT_TRANSITION_CONFLICT"
    assert resolve_open.status_code == 409
    assert resolve_open.json()["code"] == "ALERT_TRANSITION_CONFLICT"

    with sessions() as session:
        persisted_open_alert = session.get(Alert, open_alert.id)
        assert persisted_open_alert is not None
        assert persisted_open_alert.status == "open"


@pytest.mark.parametrize(
    "authorization",
    [None, "invalid", "Bearer", "Basic token", "Bearer invalid"],
)
def test_business_endpoint_rejects_missing_or_invalid_api_key(
    authorization: str | None,
) -> None:
    sessions, _, _, _, _ = _setup()

    response = asyncio.run(
        _get(create_app(session_factory=sessions), authorization=authorization)
    )

    assert response.status_code == 401
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "INVALID_API_KEY"


def test_business_endpoint_authenticates_dashboard_account_through_bff_token() -> None:
    sessions, business, _, _, _ = _setup()
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    account_id = _dashboard_account(sessions, business.id)

    token = jwt.encode(
        {
            "sub": str(account_id),
            "token_use": "dashboard_bff",
            "iss": "zimfiscit-dashboard",
            "aud": "zimfiscit-api",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=1),
        },
        secret,
        algorithm="HS256",
    )
    app = create_app(settings=settings, session_factory=sessions)
    response = asyncio.run(_get(app, authorization=f"Bearer {token}"))

    assert response.status_code == 200
    assert response.json()["id"] == str(business.id)


def test_dashboard_bff_token_can_read_each_dashboard_resource() -> None:
    sessions, business, _, device, _, _ = _receipt_setup()
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    account_id = _dashboard_account(sessions, business.id)
    with sessions.begin() as session:
        session.add(
            Alert(
                device_id=device.id,
                type="device_blocked",
                severity="Critical",
                status="open",
            )
        )
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(account_id),
            "token_use": "dashboard_bff",
            "iss": "zimfiscit-dashboard",
            "aud": "zimfiscit-api",
            "iat": now,
            "exp": now + timedelta(minutes=1),
        },
        secret,
        algorithm="HS256",
    )
    app = create_app(settings=settings, session_factory=sessions)
    authorization = f"Bearer {token}"

    for path in (
        "/api/v1/business",
        "/api/v1/devices",
        "/api/v1/receipts?limit=100",
        "/api/v1/fiscal-days?limit=100",
        f"/api/v1/devices/{device.id}/fiscal-day",
        "/api/v1/alerts?limit=100",
    ):
        response = asyncio.run(_get(app, authorization=authorization, path=path))
        assert response.status_code == 200, path

    alerts = asyncio.run(
        _get(app, authorization=authorization, path="/api/v1/alerts?limit=100")
    )
    assert alerts.json()["items"][0]["type"] == "device_blocked"


def test_business_endpoint_rejects_invalid_bff_tokens() -> None:
    sessions, business, _, _, _ = _setup()
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    account_id = _dashboard_account(sessions, business.id)

    now = datetime.now(UTC)
    claims = {
        "sub": str(account_id),
        "token_use": "dashboard_bff",
        "iss": "zimfiscit-dashboard",
        "aud": "zimfiscit-api",
        "iat": now,
        "exp": now + timedelta(minutes=1),
    }
    invalid_tokens = [
        jwt.encode(
            {key: value for key, value in claims.items() if key != "exp"},
            secret,
            algorithm="HS256",
        ),
        jwt.encode({**claims, "token_use": "api_key"}, secret, algorithm="HS256"),
        jwt.encode({**claims, "iss": "another-service"}, secret, algorithm="HS256"),
        jwt.encode({**claims, "aud": "another-api"}, secret, algorithm="HS256"),
        jwt.encode(
            {**claims, "exp": now - timedelta(seconds=1)},
            secret,
            algorithm="HS256",
        ),
        jwt.encode(claims, "x" * 32, algorithm="HS256"),
    ]
    app = create_app(settings=settings, session_factory=sessions)

    for token in invalid_tokens:
        response = asyncio.run(_get(app, authorization=f"Bearer {token}"))
        assert response.status_code == 401
        assert response.json()["code"] == "INVALID_API_KEY"


def test_business_endpoint_rejects_bff_token_when_secret_is_not_configured() -> None:
    sessions, business, _, _, _ = _setup()
    account_id = _dashboard_account(sessions, business.id)
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(account_id),
            "token_use": "dashboard_bff",
            "iss": "zimfiscit-dashboard",
            "aud": "zimfiscit-api",
            "iat": now,
            "exp": now + timedelta(minutes=1),
        },
        "s" * 32,
        algorithm="HS256",
    )
    settings = Settings.from_env(
        {"APP_ENV": "test", "DATABASE_URL": "sqlite:///:memory:"}
    )

    response = asyncio.run(
        _get(
            create_app(settings=settings, session_factory=sessions),
            authorization=f"Bearer {token}",
        )
    )

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_API_KEY"


def test_business_endpoint_does_not_authenticate_unlinked_dashboard_account() -> None:
    sessions, _, _, _, _ = _setup()
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "token_use": "dashboard_bff",
            "iss": "zimfiscit-dashboard",
            "aud": "zimfiscit-api",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=1),
        },
        secret,
        algorithm="HS256",
    )

    response = asyncio.run(
        _get(
            create_app(settings=settings, session_factory=sessions),
            authorization=f"Bearer {token}",
        )
    )

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_API_KEY"


def test_business_endpoint_rejects_revoked_and_device_scoped_keys() -> None:
    sessions, business, _, device, keys = _setup()
    revoked = keys.issue(
        business_id=business.id,
        name="Revoked",
        scope=ApiKeyScope.BUSINESS,
    )
    scoped = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    assert keys.revoke(business_id=business.id, api_key_id=revoked.id)
    app = create_app(session_factory=sessions)

    revoked_response = asyncio.run(_get(app, authorization=f"Bearer {revoked.token}"))
    scoped_response = asyncio.run(_get(app, authorization=f"Bearer {scoped.token}"))

    assert revoked_response.status_code == 401
    assert scoped_response.status_code == 404
    assert scoped_response.json()["code"] == "BUSINESS_NOT_FOUND"


def test_business_endpoint_returns_service_unavailable_without_database() -> None:
    response = asyncio.run(_get(create_app(), authorization=f"Bearer {uuid4()}"))

    assert response.status_code == 503
    assert response.json()["code"] == "DATABASE_NOT_CONFIGURED"


def test_business_endpoint_documents_bearer_authentication() -> None:
    operation = create_app().openapi()["paths"]["/api/v1/business"]["get"]

    assert operation["security"] == [{"HTTPBearer": []}]


def test_dashboard_can_manage_api_keys_without_exposing_secrets() -> None:
    sessions, business, _, device, _ = _setup()
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    account_id = _dashboard_account(sessions, business.id)
    app = create_app(session_factory=sessions, settings=settings)
    token = jwt.encode(
        {
            "sub": str(account_id),
            "token_use": "dashboard_bff",
            "iss": "zimfiscit-dashboard",
            "aud": "zimfiscit-api",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=1),
        },
        secret,
        algorithm="HS256",
    )
    auth = f"Bearer {token}"

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            created = await client.post(
                "/api/v1/api-keys",
                headers={"Authorization": auth},
                json={
                    "name": "ERP integration",
                    "scope": "business",
                },
            )
            assert created.status_code == 201
            created_body = created.json()
            assert created_body["name"] == "ERP integration"
            assert created_body["scope"] == "business"
            assert created_body["device_id"] is None
            assert created_body["token"].startswith("zfg_")
            assert "key_hash" not in created_body

            listed = await client.get(
                "/api/v1/api-keys",
                headers={"Authorization": auth},
            )
            assert listed.status_code == 200
            listed_body = listed.json()
            assert len(listed_body) == 1
            assert listed_body[0]["id"] == created_body["id"]
            assert listed_body[0]["key_prefix"] == created_body["key_prefix"]
            assert "token" not in listed_body[0]
            assert "key_hash" not in listed_body[0]

            revoked = await client.delete(
                f"/api/v1/api-keys/{created_body['id']}",
                headers={"Authorization": auth},
            )
            assert revoked.status_code == 204

            listed_after = await client.get(
                "/api/v1/api-keys",
                headers={"Authorization": auth},
            )
            assert listed_after.status_code == 200
            assert listed_after.json()[0]["revoked_at"] is not None

    asyncio.run(scenario())


def test_api_key_management_rejects_api_keys_and_foreign_access() -> None:
    sessions, business, other_business, device, service = _setup()
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    account_id = _dashboard_account(sessions, business.id)
    app = create_app(session_factory=sessions, settings=settings)
    dashboard_token = jwt.encode(
        {
            "sub": str(account_id),
            "token_use": "dashboard_bff",
            "iss": "zimfiscit-dashboard",
            "aud": "zimfiscit-api",
            "iat": datetime.now(UTC),
            "exp": datetime.now(UTC) + timedelta(minutes=1),
        },
        secret,
        algorithm="HS256",
    )
    dashboard_auth = f"Bearer {dashboard_token}"
    business_key = service.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    foreign_key = service.issue(
        business_id=other_business.id,
        name="Foreign",
        scope=ApiKeyScope.BUSINESS,
    )

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            forbidden = await client.get(
                "/api/v1/api-keys",
                headers={"Authorization": f"Bearer {business_key.token}"},
            )
            assert forbidden.status_code == 403
            assert forbidden.json()["code"] == "DASHBOARD_SESSION_REQUIRED"

            invalid_device = await client.post(
                "/api/v1/api-keys",
                headers={"Authorization": dashboard_auth},
                json={
                    "name": "Bad device",
                    "scope": "device",
                    "device_id": str(uuid4()),
                },
            )
            assert invalid_device.status_code == 422
            assert invalid_device.json()["code"] == "INVALID_API_KEY_REQUEST"

            wrong_business_revoke = await client.delete(
                f"/api/v1/api-keys/{foreign_key.id}",
                headers={"Authorization": dashboard_auth},
            )
            assert wrong_business_revoke.status_code == 404
            assert wrong_business_revoke.json()["code"] == "API_KEY_NOT_FOUND"

    asyncio.run(scenario())


def test_app_from_environment_connects_the_business_endpoint(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = tmp_path / "app.db"
    setup_engine = create_engine(f"sqlite:///{database_path}")
    Base.metadata.create_all(setup_engine)
    with Session(setup_engine) as session:
        business = Business(name="Example", tin="1234567890")
        session.add(business)
        session.commit()
        business_id = business.id
    setup_engine.dispose()

    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{database_path}")
    monkeypatch.setenv("LOG_LEVEL", "ERROR")
    app = create_app_from_env()
    issued = ApiKeyService(app.state.session_factory).issue(
        business_id=business_id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )

    response = asyncio.run(
        _get_with_lifespan(
            app,
            authorization=f"Bearer {issued.token}",
        )
    )

    assert response.status_code == 200
    assert response.json()["id"] == str(business_id)


def test_dashboard_login_returns_subject_for_valid_credentials() -> None:
    sessions, business, _, _, _ = _setup()
    account = AccountService(sessions).create(
        email="owner@example.com",
        password="correct horse battery staple",
        business_id=business.id,
        name="Owner",
    )
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    app = create_app(settings=settings, session_factory=sessions)

    async def scenario() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            return await client.post(
                "/api/v1/dashboard-auth/login",
                headers={"X-Dashboard-BFF-Secret": secret},
                json={
                    "email": " Owner@Example.com ",
                    "password": "correct horse battery staple",
                },
            )

    response = asyncio.run(scenario())

    assert response.status_code == 200
    assert response.json() == {
        "subject": str(account.id),
        "email": "owner@example.com",
        "name": "Owner",
    }


@pytest.mark.parametrize(
    "credentials",
    [
        {"email": "owner@example.com", "password": "wrong password value"},
        {"email": "nobody@example.com", "password": "correct horse battery staple"},
    ],
)
def test_dashboard_login_rejects_invalid_credentials(
    credentials: dict[str, str],
) -> None:
    sessions, business, _, _, _ = _setup()
    AccountService(sessions).create(
        email="owner@example.com",
        password="correct horse battery staple",
        business_id=business.id,
    )
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    app = create_app(settings=settings, session_factory=sessions)

    async def scenario() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            return await client.post(
                "/api/v1/dashboard-auth/login",
                headers={"X-Dashboard-BFF-Secret": secret},
                json=credentials,
            )

    response = asyncio.run(scenario())

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_CREDENTIALS"


def test_dashboard_login_requires_the_bff_client_secret() -> None:
    sessions, business, _, _, _ = _setup()
    AccountService(sessions).create(
        email="owner@example.com",
        password="correct horse battery staple",
        business_id=business.id,
    )
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    app = create_app(settings=settings, session_factory=sessions)

    async def scenario() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            return await client.post(
                "/api/v1/dashboard-auth/login",
                json={
                    "email": "owner@example.com",
                    "password": "correct horse battery staple",
                },
            )

    response = asyncio.run(scenario())

    assert response.status_code == 401
    assert response.json()["code"] == "INVALID_DASHBOARD_CLIENT"


def test_dashboard_login_requires_configured_bff_secret() -> None:
    sessions, business, _, _, _ = _setup()
    AccountService(sessions).create(
        email="owner@example.com",
        password="correct horse battery staple",
        business_id=business.id,
    )
    settings = Settings.from_env(
        {"APP_ENV": "test", "DATABASE_URL": "sqlite:///:memory:"}
    )
    app = create_app(settings=settings, session_factory=sessions)

    async def scenario() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            return await client.post(
                "/api/v1/dashboard-auth/login",
                headers={"X-Dashboard-BFF-Secret": "s" * 32},
                json={
                    "email": "owner@example.com",
                    "password": "correct horse battery staple",
                },
            )

    response = asyncio.run(scenario())

    assert response.status_code == 503
    assert response.json()["code"] == "DASHBOARD_AUTH_NOT_CONFIGURED"


def test_business_can_create_and_update_local_device_metadata() -> None:
    sessions, business, _, _, keys = _setup()
    business_key = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {business_key.token}"

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            created = await client.post(
                "/api/v1/devices",
                headers={"Authorization": auth},
                json={
                    "environment": "test",
                    "zimra_device_id": 20001,
                    "serial_no": " LOCAL-DEV-1 ",
                    "model_name": "Server",
                    "model_version": "v1",
                    "branch_name": "Borrowdale",
                    "day_max_hrs": 24,
                },
            )
            assert created.status_code == 201
            body = created.json()
            assert body["status"] == "pending"
            assert body["serial_no"] == "LOCAL-DEV-1"
            assert body["branch_name"] == "Borrowdale"
            assert body["day_max_hrs"] == 24
            assert body["certificate_valid_till"] is None
            assert body["config_synced_at"] is None
            assert body["last_ping_at"] is None

            duplicate = await client.post(
                "/api/v1/devices",
                headers={"Authorization": auth},
                json={
                    "environment": "test",
                    "zimra_device_id": 20001,
                    "serial_no": "LOCAL-DEV-2",
                    "model_name": "Server",
                    "model_version": "v1",
                },
            )
            assert duplicate.status_code == 409
            assert duplicate.json()["code"] == "DEVICE_ALREADY_EXISTS"

            updated = await client.patch(
                f"/api/v1/devices/{body['id']}",
                headers={"Authorization": auth},
                json={
                    "branch_name": "Avondale",
                    "day_end_notify_hrs": 2,
                },
            )
            assert updated.status_code == 200
            updated_body = updated.json()
            assert updated_body["branch_name"] == "Avondale"
            assert updated_body["day_max_hrs"] == 24
            assert updated_body["day_end_notify_hrs"] == 2
            assert updated_body["status"] == "pending"

            forbidden_field = await client.patch(
                f"/api/v1/devices/{body['id']}",
                headers={"Authorization": auth},
                json={"status": "active"},
            )
            assert forbidden_field.status_code == 400
            assert forbidden_field.json()["code"] == "REQUEST_VALIDATION_ERROR"

    asyncio.run(scenario())


def test_device_mutations_reject_device_scope_and_other_businesses() -> None:
    sessions, business, other_business, device, keys = _setup()
    device_key = keys.issue(
        business_id=business.id,
        name="POS",
        scope=ApiKeyScope.DEVICE,
        device_id=device.id,
    )
    other_key = keys.issue(
        business_id=other_business.id,
        name="Other ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            create_denied = await client.post(
                "/api/v1/devices",
                headers={"Authorization": f"Bearer {device_key.token}"},
                json={
                    "zimra_device_id": 20002,
                    "serial_no": "DENIED-1",
                    "model_name": "Server",
                    "model_version": "v1",
                },
            )
            assert create_denied.status_code == 403
            assert create_denied.json()["code"] == "BUSINESS_SCOPE_REQUIRED"

            update_denied = await client.patch(
                f"/api/v1/devices/{device.id}",
                headers={"Authorization": f"Bearer {device_key.token}"},
                json={"branch_name": "Nope"},
            )
            assert update_denied.status_code == 403
            assert update_denied.json()["code"] == "BUSINESS_SCOPE_REQUIRED"

            wrong_business = await client.patch(
                f"/api/v1/devices/{device.id}",
                headers={"Authorization": f"Bearer {other_key.token}"},
                json={"branch_name": "Hijack"},
            )
            assert wrong_business.status_code == 404
            assert wrong_business.json()["code"] == "DEVICE_NOT_FOUND"

    asyncio.run(scenario())


def test_dashboard_signup_creates_account_and_business_and_rejects_conflicts() -> None:
    sessions, _, _, _, _ = _setup()
    secret = "s" * 32
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": secret,
        }
    )
    app = create_app(settings=settings, session_factory=sessions)

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            created = await client.post(
                "/api/v1/dashboard-auth/signup",
                headers={"X-Dashboard-BFF-Secret": secret},
                json={
                    "email": " NewUser@Example.com ",
                    "password": "correct horse battery staple",
                    "name": "New Owner",
                    "business_name": "Harare Retail",
                    "tin": "9988776655",
                    "vat_number": "112233445",
                },
            )
            assert created.status_code == 201
            created_body = created.json()
            assert created_body["email"] == "newuser@example.com"
            assert created_body["name"] == "New Owner"
            subject = created_body["subject"]

            bff_token = jwt.encode(
                {
                    "sub": subject,
                    "token_use": "dashboard_bff",
                    "iss": "zimfiscit-dashboard",
                    "aud": "zimfiscit-api",
                    "iat": datetime.now(UTC),
                    "exp": datetime.now(UTC) + timedelta(minutes=1),
                },
                secret,
                algorithm="HS256",
            )
            biz = await client.get(
                "/api/v1/business",
                headers={"Authorization": f"Bearer {bff_token}"},
            )
            assert biz.status_code == 200
            assert biz.json()["name"] == "Harare Retail"
            assert biz.json()["tin"] == "9988776655"
            assert biz.json()["vat_number"] == "112233445"

            dup_email = await client.post(
                "/api/v1/dashboard-auth/signup",
                headers={"X-Dashboard-BFF-Secret": secret},
                json={
                    "email": "newuser@example.com",
                    "password": "correct horse battery staple",
                    "business_name": "Other Biz",
                    "tin": "1111222233",
                },
            )
            assert dup_email.status_code == 409
            assert dup_email.json()["code"] == "ACCOUNT_OR_BUSINESS_EXISTS"

            dup_tin = await client.post(
                "/api/v1/dashboard-auth/signup",
                headers={"X-Dashboard-BFF-Secret": secret},
                json={
                    "email": "other@example.com",
                    "password": "correct horse battery staple",
                    "business_name": "Other Biz",
                    "tin": "9988776655",
                },
            )
            assert dup_tin.status_code == 409
            assert dup_tin.json()["code"] == "ACCOUNT_OR_BUSINESS_EXISTS"

            bad_tin = await client.post(
                "/api/v1/dashboard-auth/signup",
                headers={"X-Dashboard-BFF-Secret": secret},
                json={
                    "email": "badtin@example.com",
                    "password": "correct horse battery staple",
                    "business_name": "Bad TIN Biz",
                    "tin": "12345abcde",
                },
            )
            assert bad_tin.status_code == 422
            assert bad_tin.json()["code"] == "INVALID_SIGNUP_REQUEST"

            no_secret = await client.post(
                "/api/v1/dashboard-auth/signup",
                json={
                    "email": "nosecret@example.com",
                    "password": "correct horse battery staple",
                    "business_name": "No Secret Biz",
                    "tin": "2233445566",
                },
            )
            assert no_secret.status_code == 401
            assert no_secret.json()["code"] == "INVALID_DASHBOARD_CLIENT"

    asyncio.run(scenario())


def test_local_fiscal_day_open_and_close_transitions() -> None:
    sessions, business, other_business, device, keys = _setup()
    with sessions.begin() as session:
        blocked = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=20099,
            serial_no="BLOCKED-1",
            model_name="Server",
            model_version="v1",
            status="blocked",
        )
        session.add(blocked)
        session.flush()
        blocked_id = blocked.id

    business_key = keys.issue(
        business_id=business.id,
        name="ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    other_key = keys.issue(
        business_id=other_business.id,
        name="Other ERP",
        scope=ApiKeyScope.BUSINESS,
    )
    app = create_app(session_factory=sessions)
    auth = f"Bearer {business_key.token}"

    async def scenario() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            opened = await client.post(
                f"/api/v1/devices/{device.id}/fiscal-day/open",
                headers={"Authorization": auth},
            )
            assert opened.status_code == 201
            day1 = opened.json()
            assert day1["fiscal_day_no"] == 1
            assert day1["status"] == "Opened"
            assert day1["opened_at_local"] is not None
            assert day1["closed_at_local"] is None
            assert day1["counters_provisional"] is True

            dup_open = await client.post(
                f"/api/v1/devices/{device.id}/fiscal-day/open",
                headers={"Authorization": auth},
            )
            assert dup_open.status_code == 409
            assert dup_open.json()["code"] == "FISCAL_DAY_ALREADY_OPEN"

            closed = await client.post(
                f"/api/v1/devices/{device.id}/fiscal-day/close",
                headers={"Authorization": auth},
            )
            assert closed.status_code == 200
            day1_closed = closed.json()
            assert day1_closed["status"] == "Closed"
            assert day1_closed["closed_at_local"] is not None

            close_again = await client.post(
                f"/api/v1/devices/{device.id}/fiscal-day/close",
                headers={"Authorization": auth},
            )
            assert close_again.status_code == 409
            assert close_again.json()["code"] == "FISCAL_DAY_NOT_OPEN"

            reopened = await client.post(
                f"/api/v1/devices/{device.id}/fiscal-day/open",
                headers={"Authorization": auth},
            )
            assert reopened.status_code == 201
            assert reopened.json()["fiscal_day_no"] == 2
            assert reopened.json()["status"] == "Opened"

            blocked_open = await client.post(
                f"/api/v1/devices/{blocked_id}/fiscal-day/open",
                headers={"Authorization": auth},
            )
            assert blocked_open.status_code == 409
            assert blocked_open.json()["code"] == "DEVICE_STATE_INVALID"

            foreign_close = await client.post(
                f"/api/v1/devices/{device.id}/fiscal-day/close",
                headers={"Authorization": f"Bearer {other_key.token}"},
            )
            assert foreign_close.status_code == 404
            assert foreign_close.json()["code"] == "DEVICE_NOT_FOUND"

    asyncio.run(scenario())

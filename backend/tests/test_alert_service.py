from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.alert_service import AlertGenerationService
from zimfiscit.models import Alert, Base, Business, Device, FiscalDay, Receipt


def _setup() -> tuple[sessionmaker[Session], Device, FiscalDay, UUID]:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions.begin() as session:
        business = Business(name="Alert test", tin="1234567890")
        session.add(business)
        session.flush()
        device = Device(
            business_id=business.id,
            environment="test",
            zimra_device_id=123,
            serial_no="ALERT-1",
            model_name="Test model",
            model_version="1",
            status="blocked",
        )
        session.add(device)
        session.flush()
        fiscal_day = FiscalDay(
            device_id=device.id,
            fiscal_day_no=1,
            status="CloseFailed",
            closing_error_code="FD-001",
        )
        session.add(fiscal_day)
        session.flush()
        for global_no, color in enumerate(("Red", "Grey"), start=1):
            session.add(
                Receipt(
                    business_id=business.id,
                    device_id=device.id,
                    fiscal_day_id=fiscal_day.id,
                    receipt_global_no=global_no,
                    receipt_counter=global_no,
                    invoice_no=f"INV-{global_no}",
                    receipt_type="FiscalInvoice",
                    currency="USD",
                    receipt_total=Decimal("1.00"),
                    request_hash=bytes(32),
                    request_payload={},
                    status="accepted",
                    receipt_date_local=datetime(2026, 12, 5, 10),
                    lines_tax_inclusive=True,
                    print_form="Receipt48",
                    validation_color=color,
                )
            )
        session.flush()
        return sessions, device, fiscal_day, business.id


def test_reconciliation_creates_and_updates_deduplicated_alerts() -> None:
    sessions, device, fiscal_day, business_id = _setup()
    service = AlertGenerationService(sessions)

    first = service.reconcile_device(device.id)
    assert len(first.created_alert_ids) == 4
    assert first.updated_alert_ids == ()

    with sessions() as session:
        alerts = session.scalars(
            select(Alert).where(Alert.device_id == device.id)
        ).all()
    by_type = {alert.type: alert for alert in alerts}
    assert {name: alert.severity for name, alert in by_type.items()} == {
        "device_blocked": "Critical",
        "close_failed": "Critical",
        "receipt_red": "Critical",
        "receipt_grey": "Warning",
    }
    assert by_type["close_failed"].details == {
        "fiscal_day_no": 1,
        "description": "The fiscal-day close failed.",
        "recommended_action": ("Review the close error and reconcile before retrying."),
        "error_code": "FD-001",
    }
    assert by_type["receipt_red"].details["receipt_count"] == 1

    repeated = service.reconcile_device(device.id)
    assert repeated.created_alert_ids == ()
    assert repeated.updated_alert_ids == ()

    with sessions.begin() as session:
        session.add(
            Receipt(
                business_id=business_id,
                device_id=device.id,
                fiscal_day_id=fiscal_day.id,
                receipt_global_no=3,
                receipt_counter=3,
                invoice_no="INV-3",
                receipt_type="FiscalInvoice",
                currency="USD",
                receipt_total=Decimal("1.00"),
                request_hash=bytes(32),
                request_payload={},
                status="accepted",
                receipt_date_local=datetime(2026, 12, 5, 10),
                lines_tax_inclusive=True,
                print_form="Receipt48",
                validation_color="Red",
            )
        )

    updated = service.reconcile_device(device.id)
    assert updated.created_alert_ids == ()
    assert updated.updated_alert_ids == (by_type["receipt_red"].id,)

    with sessions() as session:
        red_alert = session.get(Alert, by_type["receipt_red"].id)
        assert red_alert is not None
        assert red_alert.details is not None
        assert red_alert.details["receipt_count"] == 2
        assert (
            len(
                session.scalars(
                    select(Alert).where(
                        Alert.device_id == device.id,
                        Alert.type == "receipt_red",
                        Alert.status == "open",
                    )
                ).all()
            )
            == 1
        )


def test_reconcile_all_scans_devices_and_aggregates_results() -> None:
    sessions, device, _, _ = _setup()
    service = AlertGenerationService(sessions)

    first = service.reconcile_all()
    assert len(first.created_alert_ids) == 4
    assert first.updated_alert_ids == ()

    repeated = service.reconcile_all()
    assert repeated.created_alert_ids == ()
    assert repeated.updated_alert_ids == ()

    with sessions() as session:
        open_alerts = session.scalars(
            select(Alert).where(
                Alert.device_id == device.id,
                Alert.status == "open",
            )
        ).all()
    assert len(open_alerts) == 4


def test_reconciliation_preserves_operator_state_and_does_not_auto_resolve() -> None:
    sessions, device, fiscal_day, _ = _setup()
    service = AlertGenerationService(sessions)
    service.reconcile_device(device.id)

    with sessions.begin() as session:
        red_alert = session.scalar(
            select(Alert).where(
                Alert.device_id == device.id,
                Alert.type == "receipt_red",
            )
        )
        assert red_alert is not None
        red_alert.status = "acknowledged"
        red_alert.acknowledged_at = datetime(2026, 12, 5, tzinfo=UTC)
        red_alert_id = red_alert.id

        stored_device = session.get(Device, device.id)
        stored_day = session.get(FiscalDay, fiscal_day.id)
        assert stored_device is not None
        assert stored_day is not None
        stored_device.status = "active"
        stored_day.status = "Closed"
        for receipt in session.scalars(
            select(Receipt).where(Receipt.device_id == device.id)
        ):
            receipt.validation_color = "Green"

    result = service.reconcile_device(device.id)
    assert result.created_alert_ids == ()
    assert result.updated_alert_ids == ()

    with sessions() as session:
        acknowledged = session.get(Alert, red_alert_id)
        assert acknowledged is not None
        assert acknowledged.status == "acknowledged"
        assert acknowledged.acknowledged_at == datetime(2026, 12, 5)
        assert (
            session.scalar(
                select(Alert.id).where(
                    Alert.device_id == device.id,
                    Alert.type == "device_blocked",
                    Alert.status == "open",
                )
            )
            is not None
        )


def test_resolved_alert_is_recreated_if_condition_remains_active() -> None:
    sessions, device, _, _ = _setup()
    service = AlertGenerationService(sessions)
    service.reconcile_device(device.id)

    with sessions.begin() as session:
        alert = session.scalar(
            select(Alert).where(
                Alert.device_id == device.id,
                Alert.type == "device_blocked",
            )
        )
        assert alert is not None
        alert.status = "resolved"
        alert.resolved_at = datetime(2026, 12, 5, tzinfo=UTC)
        old_alert_id = alert.id

    result = service.reconcile_device(device.id)
    assert len(result.created_alert_ids) == 1
    assert result.updated_alert_ids == ()
    assert result.created_alert_ids[0] != old_alert_id

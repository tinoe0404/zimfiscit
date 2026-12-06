from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.models import Alert, Device, FiscalDay, Receipt


class AlertGenerationError(Exception):
    pass


class AlertDeviceNotFoundError(AlertGenerationError):
    pass


@dataclass(frozen=True)
class AlertReconciliationResult:
    created_alert_ids: tuple[UUID, ...]
    updated_alert_ids: tuple[UUID, ...]


@dataclass(frozen=True)
class _AlertCondition:
    severity: str
    details: dict[str, object]


class AlertGenerationService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def reconcile_all(self) -> AlertReconciliationResult:
        with self._sessions() as session:
            device_ids = session.scalars(select(Device.id).order_by(Device.id)).all()

        created_ids: list[UUID] = []
        updated_ids: list[UUID] = []
        for device_id in device_ids:
            result = self.reconcile_device(device_id)
            created_ids.extend(result.created_alert_ids)
            updated_ids.extend(result.updated_alert_ids)
        return AlertReconciliationResult(
            tuple(created_ids),
            tuple(updated_ids),
        )

    def reconcile_device(self, device_id: UUID) -> AlertReconciliationResult:
        with self._sessions.begin() as session:
            device = session.scalar(
                select(Device).where(Device.id == device_id).with_for_update()
            )
            if device is None:
                raise AlertDeviceNotFoundError("Device does not exist.")

            conditions = self._conditions_for_device(session, device)
            if not conditions:
                return AlertReconciliationResult((), ())

            active_alerts = session.scalars(
                select(Alert)
                .where(
                    Alert.device_id == device.id,
                    Alert.type.in_(conditions),
                    Alert.status.in_(("open", "acknowledged")),
                )
                .order_by(
                    case((Alert.status == "open", 0), else_=1),
                    Alert.opened_at.desc(),
                )
                .with_for_update()
            ).all()
            alerts_by_type: dict[str, Alert] = {}
            for alert in active_alerts:
                alerts_by_type.setdefault(alert.type, alert)

            created_ids: list[UUID] = []
            updated_ids: list[UUID] = []
            for alert_type, condition in conditions.items():
                existing_alert = alerts_by_type.get(alert_type)
                if existing_alert is None:
                    alert = Alert(
                        device_id=device.id,
                        type=alert_type,
                        severity=condition.severity,
                        status="open",
                        opened_at=datetime.now(UTC),
                        details=condition.details,
                    )
                    session.add(alert)
                    session.flush()
                    created_ids.append(alert.id)
                    continue

                if (
                    existing_alert.severity != condition.severity
                    or existing_alert.details != condition.details
                ):
                    existing_alert.severity = condition.severity
                    existing_alert.details = condition.details
                    updated_ids.append(existing_alert.id)

            return AlertReconciliationResult(
                tuple(created_ids),
                tuple(updated_ids),
            )

    @staticmethod
    def _conditions_for_device(
        session: Session,
        device: Device,
    ) -> dict[str, _AlertCondition]:
        conditions: dict[str, _AlertCondition] = {}
        if device.status == "blocked":
            conditions["device_blocked"] = _AlertCondition(
                "Critical",
                {
                    "description": "The device is blocked in stored configuration.",
                    "recommended_action": (
                        "Review the device status before accepting more receipts."
                    ),
                },
            )

        failed_day = session.scalar(
            select(FiscalDay)
            .where(
                FiscalDay.device_id == device.id,
                FiscalDay.status == "CloseFailed",
            )
            .order_by(FiscalDay.fiscal_day_no.desc())
            .limit(1)
        )
        if failed_day is not None:
            details: dict[str, object] = {
                "fiscal_day_no": failed_day.fiscal_day_no,
                "description": "The fiscal-day close failed.",
                "recommended_action": (
                    "Review the close error and reconcile before retrying."
                ),
            }
            if failed_day.closing_error_code is not None:
                details["error_code"] = failed_day.closing_error_code
            conditions["close_failed"] = _AlertCondition("Critical", details)

        receipt_counts = session.execute(
            select(Receipt.validation_color, func.count(Receipt.id))
            .where(
                Receipt.device_id == device.id,
                Receipt.status == "accepted",
                Receipt.validation_color.in_(("Red", "Grey")),
            )
            .group_by(Receipt.validation_color)
        ).all()
        counts = {color: count for color, count in receipt_counts}
        if counts.get("Red", 0) > 0:
            conditions["receipt_red"] = _AlertCondition(
                "Critical",
                {
                    "receipt_count": counts["Red"],
                    "description": "Accepted receipts have Red validation results.",
                    "recommended_action": (
                        "Review receipt validation errors and correct affected "
                        "receipts."
                    ),
                },
            )
        if counts.get("Grey", 0) > 0:
            conditions["receipt_grey"] = _AlertCondition(
                "Warning",
                {
                    "receipt_count": counts["Grey"],
                    "description": "Accepted receipts have Grey validation results.",
                    "recommended_action": (
                        "Resolve the receipt sequence issue before closing the "
                        "fiscal day."
                    ),
                },
            )
        return conditions

from __future__ import annotations

import logging
import signal
from math import isfinite
from threading import Event
from types import FrameType
from typing import Protocol

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from zimfiscit.alert_delivery import AlertDeliveryService, SmtpConfig
from zimfiscit.alert_service import (
    AlertGenerationService,
    AlertReconciliationResult,
)
from zimfiscit.config import Settings
from zimfiscit.observability import configure_logging


class AlertReconciler(Protocol):
    def reconcile_all(self) -> AlertReconciliationResult: ...


class AlertReconciliationWorker:
    def __init__(
        self,
        reconciler: AlertReconciler,
        poll_seconds: float = 60.0,
        delivery_service: AlertDeliveryService | None = None,
    ) -> None:
        if not isfinite(poll_seconds) or poll_seconds <= 0:
            raise ValueError("poll_seconds must be a positive number")
        self._reconciler = reconciler
        self._poll_seconds = poll_seconds
        self._delivery_service = delivery_service
        self._logger = logging.getLogger("zimfiscit.alert_worker")

    def reconcile_once(self) -> AlertReconciliationResult:
        result = self._reconciler.reconcile_all()
        delivery_extra: dict[str, object] = {}
        if self._delivery_service is not None:
            delivery = self._delivery_service.deliver_for_reconciliation(
                result.created_alert_ids
            )
            delivery_extra = {
                "webhooks_enqueued": delivery.webhooks_enqueued,
                "webhooks_delivered": delivery.webhooks_delivered,
                "webhooks_failed": delivery.webhooks_failed,
                "emails_sent": delivery.emails_sent,
                "emails_failed": delivery.emails_failed,
            }
        self._logger.info(
            "alert_reconciliation_completed",
            extra={
                "event": "alert_reconciliation_completed",
                "created_alert_count": len(result.created_alert_ids),
                "updated_alert_count": len(result.updated_alert_ids),
                **delivery_extra,
            },
        )
        return result

    def run(self, stop_event: Event) -> None:
        self._logger.info(
            "alert_worker_started",
            extra={
                "event": "alert_worker_started",
                "poll_interval_seconds": self._poll_seconds,
            },
        )
        while not stop_event.is_set():
            self.reconcile_once()
            stop_event.wait(self._poll_seconds)
        self._logger.info(
            "alert_worker_stopped",
            extra={"event": "alert_worker_stopped"},
        )


def main() -> None:
    settings = Settings.from_env()
    configure_logging(settings.log_level)
    database_url = make_url(settings.database_url)
    if database_url.drivername in {"postgresql", "postgresql+asyncpg"}:
        database_url = database_url.set(drivername="postgresql+psycopg")
    engine = create_engine(database_url)
    sessions = sessionmaker(engine, expire_on_commit=False)
    smtp_config = (
        SmtpConfig(
            host=settings.smtp_host,
            port=settings.smtp_port,
            from_address=settings.smtp_from,
            username=settings.smtp_username,
            password=settings.smtp_password,
            use_tls=settings.smtp_use_tls,
        )
        if settings.smtp_host is not None
        else None
    )
    worker = AlertReconciliationWorker(
        AlertGenerationService(sessions),
        poll_seconds=settings.alert_reconciliation_interval_seconds,
        delivery_service=AlertDeliveryService(sessions, smtp_config=smtp_config),
    )
    stop_event = Event()
    logger = logging.getLogger("zimfiscit.alert_worker")

    def request_shutdown(signal_number: int, _frame: FrameType | None) -> None:
        del _frame
        logger.info(
            "alert_worker_shutdown_requested",
            extra={
                "event": "alert_worker_shutdown_requested",
                "signal_number": signal_number,
            },
        )
        stop_event.set()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)
    try:
        worker.run(stop_event)
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

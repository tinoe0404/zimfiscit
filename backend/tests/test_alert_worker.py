from threading import Event

import pytest

from zimfiscit.alert_service import AlertReconciliationResult
from zimfiscit.alert_worker import AlertReconciliationWorker


class Reconciler:
    def __init__(self, stop_event: Event, stop_after: int = 1) -> None:
        self.stop_event = stop_event
        self.stop_after = stop_after
        self.calls = 0

    def reconcile_all(self) -> AlertReconciliationResult:
        self.calls += 1
        if self.calls == self.stop_after:
            self.stop_event.set()
        return AlertReconciliationResult((), ())


def test_worker_reconciles_immediately_and_stops_cleanly() -> None:
    stop_event = Event()
    reconciler = Reconciler(stop_event)
    worker = AlertReconciliationWorker(reconciler, poll_seconds=0.01)

    worker.run(stop_event)

    assert reconciler.calls == 1


def test_worker_repeats_reconciliation_after_poll_interval() -> None:
    stop_event = Event()
    reconciler = Reconciler(stop_event, stop_after=2)
    worker = AlertReconciliationWorker(reconciler, poll_seconds=0.001)

    worker.run(stop_event)

    assert reconciler.calls == 2


@pytest.mark.parametrize("poll_seconds", [0, -1, float("nan"), float("inf")])
def test_worker_rejects_non_positive_or_non_finite_intervals(
    poll_seconds: float,
) -> None:
    stop_event = Event()

    with pytest.raises(ValueError, match="poll_seconds"):
        AlertReconciliationWorker(Reconciler(stop_event), poll_seconds)

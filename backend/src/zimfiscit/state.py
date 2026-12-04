from enum import StrEnum


class FiscalDayStatus(StrEnum):
    CLOSED = "Closed"
    OPENED = "Opened"
    CLOSE_INITIATED = "CloseInitiated"
    CLOSE_FAILED = "CloseFailed"


_TRANSITIONS = {
    FiscalDayStatus.CLOSED: {FiscalDayStatus.OPENED},
    FiscalDayStatus.OPENED: {FiscalDayStatus.CLOSE_INITIATED},
    FiscalDayStatus.CLOSE_INITIATED: {
        FiscalDayStatus.CLOSED,
        FiscalDayStatus.CLOSE_FAILED,
    },
    FiscalDayStatus.CLOSE_FAILED: {FiscalDayStatus.CLOSE_INITIATED},
}


def transition_day(
    current: FiscalDayStatus, target: FiscalDayStatus
) -> FiscalDayStatus:
    if target not in _TRANSITIONS[current]:
        raise ValueError(f"Invalid fiscal-day transition: {current} -> {target}")
    return target

from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import Session

from zimfiscit.models import AuditLog


def record_audit_log(
    session: Session,
    *,
    actor_type: str,
    actor_id: str,
    action: str,
    device_id: UUID | None = None,
    details: dict[str, object] | None = None,
    ip: str | None = None,
) -> AuditLog:
    """Persist an audit log entry inside the caller's database transaction."""
    entry = AuditLog(
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        device_id=device_id,
        details=details,
        ip=ip,
    )
    session.add(entry)
    return entry

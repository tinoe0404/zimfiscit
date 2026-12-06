from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from zimfiscit.models import ApiKey, Device

_TOKEN_PATTERN = re.compile(r"zfg_([0-9a-f]{8})_([A-Za-z0-9_-]{43})")


class ApiKeyScope(StrEnum):
    BUSINESS = "business"
    DEVICE = "device"


@dataclass(frozen=True)
class IssuedApiKey:
    id: UUID
    token: str


@dataclass(frozen=True)
class ApiKeyPrincipal:
    api_key_id: UUID | None
    business_id: UUID
    device_id: UUID | None


@dataclass(frozen=True)
class ApiKeyRecord:
    id: UUID
    business_id: UUID
    device_id: UUID | None
    name: str
    key_prefix: str
    scope: ApiKeyScope
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiKeyService:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def issue(
        self,
        *,
        business_id: UUID,
        name: str,
        scope: ApiKeyScope,
        device_id: UUID | None = None,
    ) -> IssuedApiKey:
        normalized_name = name.strip()
        if not normalized_name or len(normalized_name) > 100:
            raise ValueError("API key name must contain 1 to 100 characters.")
        if scope is ApiKeyScope.DEVICE and device_id is None:
            raise ValueError("Device-scoped API keys require a device.")
        if scope is ApiKeyScope.BUSINESS and device_id is not None:
            raise ValueError(
                "Business-scoped API keys cannot be restricted to a device."
            )

        prefix = secrets.token_hex(4)
        token = f"zfg_{prefix}_{secrets.token_urlsafe(32)}"
        with self._sessions.begin() as session:
            if device_id is not None:
                device = session.scalar(
                    select(Device).where(
                        Device.id == device_id,
                        Device.business_id == business_id,
                    )
                )
                if device is None:
                    raise ValueError("Device is not available to this business.")
            key = ApiKey(
                business_id=business_id,
                device_id=device_id,
                name=normalized_name,
                key_prefix=prefix,
                key_hash=hashlib.sha256(token.encode("ascii")).hexdigest(),
                scope=scope.value,
            )
            session.add(key)
            session.flush()
            return IssuedApiKey(id=key.id, token=token)

    def authenticate(self, token: str) -> ApiKeyPrincipal | None:
        match = _TOKEN_PATTERN.fullmatch(token)
        if match is None:
            return None
        prefix = match.group(1)
        with self._sessions.begin() as session:
            key = session.scalar(
                select(ApiKey).where(
                    ApiKey.key_prefix == prefix,
                    ApiKey.revoked_at.is_(None),
                )
            )
            if key is None:
                return None
            supplied_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
            if not hmac.compare_digest(key.key_hash, supplied_hash):
                return None
            key.last_used_at = datetime.now(UTC)
            return ApiKeyPrincipal(
                api_key_id=key.id,
                business_id=key.business_id,
                device_id=key.device_id,
            )

    def list(self, *, business_id: UUID) -> list[ApiKeyRecord]:
        with self._sessions() as session:
            keys = session.scalars(
                select(ApiKey)
                .where(ApiKey.business_id == business_id)
                .order_by(ApiKey.created_at.desc(), ApiKey.id.desc())
            ).all()
            return [
                ApiKeyRecord(
                    id=key.id,
                    business_id=key.business_id,
                    device_id=key.device_id,
                    name=key.name,
                    key_prefix=key.key_prefix,
                    scope=ApiKeyScope(key.scope),
                    last_used_at=key.last_used_at,
                    revoked_at=key.revoked_at,
                    created_at=key.created_at,
                )
                for key in keys
            ]

    def revoke(self, *, business_id: UUID, api_key_id: UUID) -> bool:
        with self._sessions.begin() as session:
            key = session.scalar(
                select(ApiKey).where(
                    ApiKey.id == api_key_id,
                    ApiKey.business_id == business_id,
                    ApiKey.revoked_at.is_(None),
                )
            )
            if key is None:
                return False
            key.revoked_at = datetime.now(UTC)
            return True

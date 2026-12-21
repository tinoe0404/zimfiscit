from __future__ import annotations

import json
import math
import time
from collections import deque
from threading import Lock
from typing import cast

from starlette.types import ASGIApp, Message, Receive, Scope, Send

_AUTH_PATHS = frozenset(
    {
        "/api/v1/dashboard-auth/login",
        "/api/v1/dashboard-auth/signup",
    }
)


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter keyed by (bucket, ip)."""

    def __init__(self, *, window_seconds: int = 60) -> None:
        self._window_seconds = window_seconds
        self._events: dict[tuple[str, str], deque[float]] = {}
        self._lock = Lock()

    def check(self, *, bucket: str, key: str, limit: int) -> tuple[bool, int]:
        if limit <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - self._window_seconds
        entry_key = (bucket, key)
        with self._lock:
            timestamps = self._events.get(entry_key)
            if timestamps is None:
                timestamps = deque()
                self._events[entry_key] = timestamps
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= limit:
                retry_after = max(
                    1, math.ceil(timestamps[0] + self._window_seconds - now)
                )
                return False, retry_after
            timestamps.append(now)
            return True, 0


def _client_ip(scope: Scope) -> str:
    for name, value in scope.get("headers", []):
        if isinstance(name, bytes) and isinstance(value, bytes):
            if name.lower() == b"x-forwarded-for":
                forwarded = value.decode("latin-1").split(",")[0].strip()
                if forwarded:
                    return forwarded
    client = scope.get("client")
    if isinstance(client, tuple) and client and isinstance(client[0], str):
        return str(client[0])
    return "unknown"


class RateLimitMiddleware:
    """Applies per-IP rate limits to auth and API routes."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        limiter: SlidingWindowRateLimiter,
        auth_limit_per_minute: int,
        api_limit_per_minute: int,
    ) -> None:
        self.app = app
        self._limiter = limiter
        self._auth_limit = auth_limit_per_minute
        self._api_limit = api_limit_per_minute

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = cast(str, scope.get("path", ""))
        if not path.startswith("/api/"):
            await self.app(scope, receive, send)
            return

        bucket = "auth" if path in _AUTH_PATHS else "api"
        limit = self._auth_limit if bucket == "auth" else self._api_limit
        allowed, retry_after = self._limiter.check(
            bucket=bucket,
            key=_client_ip(scope),
            limit=limit,
        )
        if allowed:
            await self.app(scope, receive, send)
            return

        body = json.dumps(
            {
                "type": "urn:zimfiscit:errors:rate_limit_exceeded",
                "title": "Too many requests",
                "status": 429,
                "code": "RATE_LIMIT_EXCEEDED",
                "detail": "Rate limit exceeded. Please wait before retrying.",
                "instance": path,
            },
            separators=(",", ":"),
        ).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    (b"content-type", b"application/problem+json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"retry-after", str(retry_after).encode("ascii")),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class SecurityHeadersMiddleware:
    """Adds baseline HTTP security headers and API no-store caching."""

    def __init__(self, app: ASGIApp, *, enable_hsts: bool = False) -> None:
        self.app = app
        self._enable_hsts = enable_hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = cast(str, scope.get("path", ""))

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))
                present = {name.lower() for name, _ in headers}
                defaults: list[tuple[bytes, bytes]] = [
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"strict-origin-when-cross-origin"),
                ]
                if path.startswith("/api/"):
                    defaults.append((b"cache-control", b"no-store"))
                if self._enable_hsts:
                    defaults.append(
                        (
                            b"strict-transport-security",
                            b"max-age=31536000; includeSubDomains",
                        )
                    )
                for header_name, header_value in defaults:
                    if header_name not in present:
                        headers.append((header_name, header_value))
                        present.add(header_name)
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)

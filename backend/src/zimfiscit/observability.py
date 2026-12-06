from __future__ import annotations

import json
import logging
import time
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_context: ContextVar[str | None] = ContextVar("request_id", default=None)

_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_JSON_FIELDS = (
    "event",
    "request_id",
    "http_method",
    "http_path",
    "status_code",
    "duration_ms",
    "error_code",
    "created_alert_count",
    "updated_alert_count",
    "poll_interval_seconds",
    "signal_number",
)


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
        }
        for field in _JSON_FIELDS:
            value = getattr(record, field, None)
            if value is not None:
                payload[field] = value
        if "request_id" not in payload:
            request_id = request_id_context.get()
            if request_id is not None:
                payload["request_id"] = request_id
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


def configure_logging(log_level: str = "INFO") -> None:
    normalized_level = log_level.upper()
    if normalized_level not in _LOG_LEVELS:
        allowed = ", ".join(sorted(_LOG_LEVELS))
        raise ValueError(f"log_level must be one of: {allowed}")

    logger = logging.getLogger("zimfiscit")
    logger.handlers.clear()
    handler = logging.StreamHandler()
    handler.setFormatter(JsonLogFormatter())
    logger.addHandler(handler)
    logger.setLevel(normalized_level)
    logger.propagate = False


def _request_id(headers: list[tuple[bytes, bytes]]) -> str:
    for name, value in headers:
        if name.lower() == b"x-request-id":
            try:
                return str(UUID(value.decode("ascii")))
            except (UnicodeDecodeError, ValueError):
                break
    return str(uuid4())


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _request_id(scope.get("headers", []))
        token: Token[str | None] = request_id_context.set(request_id)
        started_at = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = cast(int, message["status"])
                response_headers = [
                    (name, value)
                    for name, value in message.get("headers", [])
                    if name.lower() != b"x-request-id"
                ]
                response_headers.append((b"x-request-id", request_id.encode("ascii")))
                message = {**message, "headers": response_headers}
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
            route = scope.get("route")
            route_path = getattr(route, "path", "<unmatched>")
            if not isinstance(route_path, str):
                route_path = "<unmatched>"
            logging.getLogger("zimfiscit.http").info(
                "http_request",
                extra={
                    "event": "http_request",
                    "request_id": request_id,
                    "http_method": scope["method"],
                    "http_path": route_path,
                    "status_code": status_code,
                    "duration_ms": duration_ms,
                },
            )
            request_id_context.reset(token)


ProblemDetails = dict[str, str | int]


class ApiError(Exception):
    def __init__(
        self,
        *,
        status_code: int,
        code: str,
        title: str,
        detail: str,
        field: str | None = None,
        zimra_rule: str | None = None,
    ) -> None:
        if not 400 <= status_code <= 599:
            raise ValueError("API error status_code must be between 400 and 599")
        if not code or not title or not detail:
            raise ValueError("API errors require a code, title, and detail")
        self.status_code = status_code
        self.code = code
        self.title = title
        self.detail = detail
        self.field = field
        self.zimra_rule = zimra_rule
        super().__init__(detail)

    def to_problem_details(
        self, *, instance: str, request_id: str | None
    ) -> ProblemDetails:
        problem: ProblemDetails = {
            "type": f"urn:zimfiscit:errors:{self.code.lower()}",
            "title": self.title,
            "status": self.status_code,
            "code": self.code,
            "detail": self.detail,
            "instance": instance,
        }
        if self.field is not None:
            problem["field"] = self.field
        if self.zimra_rule is not None:
            problem["zimra_rule"] = self.zimra_rule
        if request_id is not None:
            problem["request_id"] = request_id
        return problem

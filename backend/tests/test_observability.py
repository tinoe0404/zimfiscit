import asyncio
import json
import logging
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI

from zimfiscit.app import create_app, register_exception_handlers
from zimfiscit.config import Settings
from zimfiscit.observability import (
    ApiError,
    JsonLogFormatter,
    RequestContextMiddleware,
    configure_logging,
)


async def _get(
    app: FastAPI, path: str, headers: dict[str, str] | None = None
) -> httpx.Response:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver"
    ) as client:
        return await client.get(path, headers=headers)


def test_request_id_is_returned_and_added_to_structured_access_log(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = create_app()
    request_id = str(uuid4())
    http_logger = logging.getLogger("zimfiscit.http")
    previous_propagate = http_logger.propagate
    http_logger.propagate = True
    http_logger.addHandler(caplog.handler)

    try:
        with caplog.at_level(logging.INFO, logger="zimfiscit.http"):
            response = asyncio.run(
                _get(
                    app,
                    "/health/live?token=must-not-be-logged",
                    headers={"X-Request-ID": request_id},
                )
            )
    finally:
        http_logger.removeHandler(caplog.handler)
        http_logger.propagate = previous_propagate

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == request_id
    access_log = next(
        record for record in caplog.records if record.name == "zimfiscit.http"
    )
    assert access_log.request_id == request_id
    assert access_log.http_path == "/health/live"
    assert "must-not-be-logged" not in access_log.http_path


def test_invalid_request_id_is_replaced() -> None:
    response = asyncio.run(
        _get(
            create_app(),
            "/health/live",
            headers={"X-Request-ID": "not-a-uuid\r\nforged"},
        )
    )

    assert response.status_code == 200
    assert (
        str(UUID(response.headers["X-Request-ID"])) == response.headers["X-Request-ID"]
    )


def test_readiness_requires_loaded_configuration() -> None:
    response = asyncio.run(_get(create_app(), "/health/ready"))

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "reason": "configuration_not_loaded",
    }


def test_readiness_reports_loaded_environment() -> None:
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "LOG_LEVEL": "INFO",
        }
    )
    response = asyncio.run(_get(create_app(settings=settings), "/health/ready"))

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "environment": "test"}


def test_api_error_returns_problem_details_and_request_id(
    caplog: pytest.LogCaptureFixture,
) -> None:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    @app.get("/receipts/{receipt_id}")
    async def receipt(receipt_id: str) -> None:
        raise ApiError(
            status_code=422,
            code="INVALID_RECEIPT",
            title="Receipt is invalid",
            detail="Receipt total does not match the lines.",
            field="lines",
            zimra_rule="RCPT019",
        )

    request_id = str(uuid4())
    http_logger = logging.getLogger("zimfiscit.http")
    previous_propagate = http_logger.propagate
    http_logger.propagate = True
    http_logger.addHandler(caplog.handler)
    try:
        with caplog.at_level(logging.INFO, logger="zimfiscit.http"):
            response = asyncio.run(
                _get(app, "/receipts/rec-1", headers={"X-Request-ID": request_id})
            )
    finally:
        http_logger.removeHandler(caplog.handler)
        http_logger.propagate = previous_propagate

    assert response.status_code == 422
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json() == {
        "type": "urn:zimfiscit:errors:invalid_receipt",
        "title": "Receipt is invalid",
        "status": 422,
        "code": "INVALID_RECEIPT",
        "detail": "Receipt total does not match the lines.",
        "instance": "/receipts/rec-1",
        "field": "lines",
        "zimra_rule": "RCPT019",
        "request_id": request_id,
    }
    access_log = next(
        record for record in caplog.records if record.name == "zimfiscit.http"
    )
    assert access_log.http_path == "/receipts/{receipt_id}"
    assert "rec-1" not in access_log.http_path


def test_request_validation_uses_problem_response() -> None:
    app = create_app()

    @app.get("/items")
    async def list_items(limit: int) -> dict[str, int]:
        return {"limit": limit}

    response = asyncio.run(_get(app, "/items?limit=invalid"))

    assert response.status_code == 400
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "REQUEST_VALIDATION_ERROR"
    assert response.json()["field"] == "query.limit"


def test_http_errors_use_problem_details() -> None:
    response = asyncio.run(_get(create_app(), "/does-not-exist"))

    assert response.status_code == 404
    assert response.headers["content-type"] == "application/problem+json"
    assert response.json()["code"] == "HTTP_404"


def test_json_formatter_emits_only_known_context_fields() -> None:
    formatter = JsonLogFormatter()
    record = logging.LogRecord(
        "zimfiscit.test",
        logging.INFO,
        __file__,
        1,
        "test_event",
        (),
        None,
    )
    record.event = "test_event"
    record.request_id = str(uuid4())
    record.password = "never-serialize"

    payload = json.loads(formatter.format(record))

    assert payload["event"] == "test_event"
    assert "password" not in payload
    assert "timestamp" in payload


def test_configure_logging_rejects_unknown_log_level() -> None:
    with pytest.raises(ValueError, match="log_level"):
        configure_logging("TRACE")

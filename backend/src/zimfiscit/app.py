from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from zimfiscit.observability import (
    ApiError,
    RequestContextMiddleware,
    configure_logging,
    request_id_context,
)


async def _api_error_handler(request: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, ApiError):
        raise TypeError("ApiError handler received an unexpected exception type")
    request_id = request_id_context.get()
    logging.getLogger("zimfiscit.api").warning(
        "api_problem",
        extra={
            "event": "api_problem",
            "request_id": request_id,
            "status_code": error.status_code,
            "error_code": error.code,
        },
    )
    return JSONResponse(
        status_code=error.status_code,
        content=error.to_problem_details(
            instance=request.url.path,
            request_id=request_id,
        ),
        media_type="application/problem+json",
    )


async def _request_validation_error_handler(
    request: Request, error: Exception
) -> JSONResponse:
    if not isinstance(error, RequestValidationError):
        raise TypeError(
            "Request validation handler received an unexpected exception type"
        )
    first_error = error.errors()[0] if error.errors() else {}
    location = first_error.get("loc", ())
    field = ".".join(str(part) for part in location if part != "body") or None
    api_error = ApiError(
        status_code=400,
        code="REQUEST_VALIDATION_ERROR",
        title="Request validation failed",
        detail="One or more request fields are invalid.",
        field=field,
    )
    return await _api_error_handler(request, api_error)


async def _http_error_handler(request: Request, error: Exception) -> JSONResponse:
    if not isinstance(error, StarletteHTTPException):
        raise TypeError("HTTP error handler received an unexpected exception type")
    api_error = ApiError(
        status_code=error.status_code,
        code=f"HTTP_{error.status_code}",
        title="HTTP request failed",
        detail="The request could not be completed.",
    )
    response = await _api_error_handler(request, api_error)
    if error.headers:
        response.headers.update(error.headers)
    return response


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApiError, _api_error_handler)
    app.add_exception_handler(RequestValidationError, _request_validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_error_handler)


def create_app(*, log_level: str = "INFO") -> FastAPI:
    configure_logging(log_level)
    app = FastAPI(title="Zimfiscit Fiscal Gateway")
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)

    @app.get("/health/live", include_in_schema=False)
    async def liveness() -> dict[str, str]:
        return {"status": "ok"}

    return app

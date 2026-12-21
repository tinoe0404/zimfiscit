from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker
from starlette.exceptions import HTTPException as StarletteHTTPException

from zimfiscit.api import router as api_router
from zimfiscit.config import AppEnvironment, Settings
from zimfiscit.observability import (
    ApiError,
    RequestContextMiddleware,
    configure_logging,
    request_id_context,
)
from zimfiscit.security import (
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiter,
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


def create_app(
    *,
    log_level: str = "INFO",
    settings: Settings | None = None,
    session_factory: sessionmaker[Session] | None = None,
    engine: Engine | None = None,
) -> FastAPI:
    configure_logging(log_level)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    app = FastAPI(title="Zimfiscit Fiscal Gateway", lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = session_factory
    auth_limit = settings.rate_limit_auth_per_minute if settings else 20
    api_limit = settings.rate_limit_api_per_minute if settings else 120
    enable_hsts = settings is not None and settings.environment in {
        AppEnvironment.STAGING,
        AppEnvironment.PRODUCTION,
    }
    app.add_middleware(
        RateLimitMiddleware,
        limiter=SlidingWindowRateLimiter(),
        auth_limit_per_minute=auth_limit,
        api_limit_per_minute=api_limit,
    )
    app.add_middleware(SecurityHeadersMiddleware, enable_hsts=enable_hsts)
    app.add_middleware(RequestContextMiddleware)
    register_exception_handlers(app)
    app.include_router(api_router)

    @app.get("/health/live", include_in_schema=False)
    async def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", include_in_schema=False)
    async def readiness(request: Request) -> JSONResponse:
        loaded_settings = getattr(request.app.state, "settings", None)
        if not isinstance(loaded_settings, Settings):
            return JSONResponse(
                status_code=503,
                content={"status": "not_ready", "reason": "configuration_not_loaded"},
            )
        sessions = getattr(request.app.state, "session_factory", None)
        if sessions is not None:
            try:
                with sessions() as session:
                    session.execute(text("SELECT 1"))
            except Exception:
                return JSONResponse(
                    status_code=503,
                    content={"status": "not_ready", "reason": "database_unavailable"},
                )
        return JSONResponse(
            status_code=200,
            content={
                "status": "ready",
                "environment": loaded_settings.environment.value,
            },
        )

    return app


def create_app_from_env() -> FastAPI:
    settings = Settings.from_env()
    database_url = make_url(settings.database_url)
    if database_url.drivername in {"postgresql", "postgresql+asyncpg"}:
        database_url = database_url.set(drivername="postgresql+psycopg")
    engine = create_engine(database_url)
    session_factory = sessionmaker(engine, expire_on_commit=False)
    return create_app(
        log_level=settings.log_level,
        settings=settings,
        session_factory=session_factory,
        engine=engine,
    )


app = create_app()

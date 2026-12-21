from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from math import isfinite
from urllib.parse import urlsplit


class AppEnvironment(StrEnum):
    DEVELOPMENT = "development"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class ConfigurationError(ValueError):
    pass


@dataclass(frozen=True)
class Settings:
    environment: AppEnvironment
    database_url: str = field(repr=False)
    log_level: str
    alert_reconciliation_interval_seconds: float = 60.0
    dashboard_bff_secret: str | None = field(default=None, repr=False)
    fdms_enabled: bool = False
    fdms_base_url: str | None = None
    fdms_timeout_seconds: float = 30.0
    fdms_client_cert: str | None = field(default=None, repr=False)
    fdms_client_key: str | None = field(default=None, repr=False)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_from: str = "alerts@zimfiscit.local"
    smtp_username: str | None = None
    smtp_password: str | None = field(default=None, repr=False)
    smtp_use_tls: bool = True
    rate_limit_auth_per_minute: int = 20
    rate_limit_api_per_minute: int = 120

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> Settings:
        values = os.environ if environ is None else environ

        try:
            environment = AppEnvironment(
                values.get("APP_ENV", AppEnvironment.DEVELOPMENT.value).lower()
            )
        except ValueError as error:
            allowed = ", ".join(item.value for item in AppEnvironment)
            raise ConfigurationError(f"APP_ENV must be one of: {allowed}") from error

        database_url = values.get("DATABASE_URL", "").strip()
        if not database_url:
            raise ConfigurationError("DATABASE_URL is required")

        parsed_url = urlsplit(database_url)
        postgres_schemes = {
            "postgresql",
            "postgresql+asyncpg",
            "postgresql+psycopg",
        }
        if parsed_url.scheme not in postgres_schemes | {"sqlite"}:
            raise ConfigurationError("DATABASE_URL must use PostgreSQL or SQLite")
        if parsed_url.scheme in postgres_schemes and (
            not parsed_url.hostname or not parsed_url.path.strip("/")
        ):
            raise ConfigurationError(
                "PostgreSQL DATABASE_URL must include a host and database name"
            )
        if (
            environment in {AppEnvironment.STAGING, AppEnvironment.PRODUCTION}
            and parsed_url.scheme not in postgres_schemes
        ):
            raise ConfigurationError(
                "Staging and production require a PostgreSQL DATABASE_URL"
            )

        log_level = values.get("LOG_LEVEL", "INFO").strip().upper()
        if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ConfigurationError(
                "LOG_LEVEL must be DEBUG, INFO, WARNING, ERROR, or CRITICAL"
            )

        try:
            alert_reconciliation_interval_seconds = float(
                values.get("ALERT_RECONCILIATION_INTERVAL_SECONDS", "60").strip()
            )
        except ValueError as error:
            raise ConfigurationError(
                "ALERT_RECONCILIATION_INTERVAL_SECONDS must be a positive number"
            ) from error
        if (
            not isfinite(alert_reconciliation_interval_seconds)
            or alert_reconciliation_interval_seconds <= 0
        ):
            raise ConfigurationError(
                "ALERT_RECONCILIATION_INTERVAL_SECONDS must be a positive number"
            )

        dashboard_bff_secret = values.get("DASHBOARD_BFF_SECRET", "").strip() or None
        if (
            dashboard_bff_secret is not None
            and len(dashboard_bff_secret.encode("utf-8")) < 32
        ):
            raise ConfigurationError(
                "DASHBOARD_BFF_SECRET must contain at least 32 bytes"
            )

        fdms_enabled_value = values.get("FDMS_ENABLED", "false").strip().lower()
        if fdms_enabled_value not in {"true", "false"}:
            raise ConfigurationError("FDMS_ENABLED must be true or false")
        fdms_enabled = fdms_enabled_value == "true"

        fdms_base_url = values.get("FDMS_BASE_URL", "").strip() or None
        if fdms_base_url is not None:
            parsed_fdms_url = urlsplit(fdms_base_url)
            if parsed_fdms_url.scheme != "https" or not parsed_fdms_url.hostname:
                raise ConfigurationError("FDMS_BASE_URL must be an HTTPS URL")

        try:
            fdms_timeout_seconds = float(
                values.get("FDMS_TIMEOUT_SECONDS", "30").strip()
            )
        except ValueError as error:
            raise ConfigurationError(
                "FDMS_TIMEOUT_SECONDS must be a positive number"
            ) from error
        if fdms_timeout_seconds <= 0:
            raise ConfigurationError("FDMS_TIMEOUT_SECONDS must be a positive number")

        fdms_client_cert = values.get("FDMS_CLIENT_CERT", "").strip() or None
        fdms_client_key = values.get("FDMS_CLIENT_KEY", "").strip() or None
        if fdms_enabled and fdms_base_url is None:
            raise ConfigurationError("FDMS_BASE_URL is required when FDMS_ENABLED=true")
        if bool(fdms_client_cert) != bool(fdms_client_key):
            raise ConfigurationError(
                "FDMS_CLIENT_CERT and FDMS_CLIENT_KEY must be provided together"
            )

        smtp_host = values.get("SMTP_HOST", "").strip() or None
        try:
            smtp_port = int(values.get("SMTP_PORT", "587").strip())
        except ValueError as error:
            raise ConfigurationError("SMTP_PORT must be a positive integer") from error
        if smtp_port <= 0 or smtp_port > 65535:
            raise ConfigurationError("SMTP_PORT must be between 1 and 65535")
        smtp_from = values.get("SMTP_FROM", "alerts@zimfiscit.local").strip()
        smtp_username = values.get("SMTP_USERNAME", "").strip() or None
        smtp_password = values.get("SMTP_PASSWORD", "").strip() or None
        smtp_use_tls_raw = values.get("SMTP_USE_TLS", "true").strip().lower()
        if smtp_use_tls_raw not in {"true", "false"}:
            raise ConfigurationError("SMTP_USE_TLS must be true or false")
        smtp_use_tls = smtp_use_tls_raw == "true"

        try:
            rate_limit_auth_per_minute = int(
                values.get("RATE_LIMIT_AUTH_PER_MINUTE", "20").strip()
            )
            rate_limit_api_per_minute = int(
                values.get("RATE_LIMIT_API_PER_MINUTE", "120").strip()
            )
        except ValueError as error:
            raise ConfigurationError(
                "RATE_LIMIT_*_PER_MINUTE must be non-negative integers"
            ) from error
        if rate_limit_auth_per_minute < 0 or rate_limit_api_per_minute < 0:
            raise ConfigurationError(
                "RATE_LIMIT_*_PER_MINUTE must be non-negative integers"
            )

        return cls(
            environment=environment,
            database_url=database_url,
            log_level=log_level,
            alert_reconciliation_interval_seconds=(
                alert_reconciliation_interval_seconds
            ),
            dashboard_bff_secret=dashboard_bff_secret,
            fdms_enabled=fdms_enabled,
            fdms_base_url=fdms_base_url,
            fdms_timeout_seconds=fdms_timeout_seconds,
            fdms_client_cert=fdms_client_cert,
            fdms_client_key=fdms_client_key,
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            smtp_from=smtp_from,
            smtp_username=smtp_username,
            smtp_password=smtp_password,
            smtp_use_tls=smtp_use_tls,
            rate_limit_auth_per_minute=rate_limit_auth_per_minute,
            rate_limit_api_per_minute=rate_limit_api_per_minute,
        )

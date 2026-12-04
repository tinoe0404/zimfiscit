from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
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

        return cls(
            environment=environment,
            database_url=database_url,
            log_level=log_level,
        )

from dataclasses import FrozenInstanceError

import pytest

from zimfiscit.config import (
    AppEnvironment,
    ConfigurationError,
    Settings,
)


def test_settings_load_and_normalize_environment_values() -> None:
    settings = Settings.from_env(
        {
            "APP_ENV": "DEVELOPMENT",
            "DATABASE_URL": "sqlite:///./dev.db",
            "LOG_LEVEL": "debug",
        }
    )

    assert settings.environment is AppEnvironment.DEVELOPMENT
    assert settings.database_url == "sqlite:///./dev.db"
    assert settings.log_level == "DEBUG"


def test_settings_require_database_url() -> None:
    with pytest.raises(ConfigurationError, match="DATABASE_URL is required"):
        Settings.from_env({"APP_ENV": "test"})


def test_production_rejects_sqlite_database() -> None:
    with pytest.raises(ConfigurationError, match="require a PostgreSQL"):
        Settings.from_env(
            {
                "APP_ENV": "production",
                "DATABASE_URL": "sqlite:///./prod.db",
            }
        )


def test_settings_reject_unknown_environment_and_log_level() -> None:
    with pytest.raises(ConfigurationError, match="APP_ENV"):
        Settings.from_env(
            {"APP_ENV": "prod", "DATABASE_URL": "postgresql://db.example/app"}
        )

    with pytest.raises(ConfigurationError, match="LOG_LEVEL"):
        Settings.from_env(
            {
                "APP_ENV": "test",
                "DATABASE_URL": "sqlite:///:memory:",
                "LOG_LEVEL": "TRACE",
            }
        )


def test_database_credentials_are_not_in_settings_repr() -> None:
    settings = Settings.from_env(
        {
            "APP_ENV": "production",
            "DATABASE_URL": "postgresql://user:secret@db.example/app",
        }
    )

    assert "secret" not in repr(settings)

    with pytest.raises(FrozenInstanceError):
        settings.log_level = "DEBUG"  # type: ignore[misc]

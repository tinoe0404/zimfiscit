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
    assert settings.alert_reconciliation_interval_seconds == 60.0


def test_alert_reconciliation_interval_is_configurable_and_positive() -> None:
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "ALERT_RECONCILIATION_INTERVAL_SECONDS": "12.5",
        }
    )

    assert settings.alert_reconciliation_interval_seconds == 12.5

    for invalid_interval in ("zero", "0", "-1", "nan", "inf"):
        with pytest.raises(
            ConfigurationError,
            match="ALERT_RECONCILIATION_INTERVAL_SECONDS",
        ):
            Settings.from_env(
                {
                    "APP_ENV": "test",
                    "DATABASE_URL": "sqlite:///:memory:",
                    "ALERT_RECONCILIATION_INTERVAL_SECONDS": invalid_interval,
                }
            )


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


def test_dashboard_bff_secret_is_optional_but_must_be_strong() -> None:
    settings = Settings.from_env(
        {
            "APP_ENV": "test",
            "DATABASE_URL": "sqlite:///:memory:",
            "DASHBOARD_BFF_SECRET": "x" * 32,
        }
    )
    assert settings.dashboard_bff_secret == "x" * 32
    assert "x" * 32 not in repr(settings)

    with pytest.raises(ConfigurationError, match="DASHBOARD_BFF_SECRET"):
        Settings.from_env(
            {
                "APP_ENV": "test",
                "DATABASE_URL": "sqlite:///:memory:",
                "DASHBOARD_BFF_SECRET": "too-short",
            }
        )


def test_fdms_requires_https_and_enable_dependencies() -> None:
    with pytest.raises(ConfigurationError, match="HTTPS"):
        Settings.from_env(
            {
                "APP_ENV": "test",
                "DATABASE_URL": "sqlite:///:memory:",
                "FDMS_ENABLED": "true",
                "FDMS_BASE_URL": "http://fdms.example",
            }
        )

    with pytest.raises(ConfigurationError, match="FDMS_BASE_URL"):
        Settings.from_env(
            {
                "APP_ENV": "test",
                "DATABASE_URL": "sqlite:///:memory:",
                "FDMS_ENABLED": "true",
            }
        )


def test_fdms_client_certificate_config_requires_key_pair() -> None:
    with pytest.raises(ConfigurationError, match="provided together"):
        Settings.from_env(
            {
                "APP_ENV": "test",
                "DATABASE_URL": "sqlite:///:memory:",
                "FDMS_CLIENT_CERT": "/secure/device.pem",
            }
        )

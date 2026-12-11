"""Unit tests for the Python test runner FILOMESA_ app config isolation policy."""

from __future__ import annotations

from tests.env_isolation import (
    ALLOWED_TEST_INFRASTRUCTURE_ENV_VARS,
    blocked_app_config_env_vars,
)


def test_blocks_app_config_vars_not_on_the_allowlist() -> None:
    blocked = blocked_app_config_env_vars(
        {
            "FILOMESA_BOOTSTRAP_CONFIG_FILE": "/etc/filomesa/bootstrap.json",
            "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN": "host-token",
            "FILOMESA_STORAGE__ENDPOINT_URL": "http://seaweedfs-s3:8333",
        }
    )

    assert blocked == [
        "FILOMESA_BOOTSTRAP_CONFIG_FILE",
        "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN",
        "FILOMESA_STORAGE__ENDPOINT_URL",
    ]


def test_keeps_allowlisted_test_infrastructure_vars() -> None:
    blocked = blocked_app_config_env_vars(dict.fromkeys(ALLOWED_TEST_INFRASTRUCTURE_ENV_VARS, "value"))

    assert blocked == []


def test_ignores_non_app_config_env_vars() -> None:
    blocked = blocked_app_config_env_vars({"PATH": "/usr/bin", "HOME": "/home/appuser", "PYTEST_XDIST_WORKER": "gw0"})

    assert blocked == []


def test_mixed_environment_blocks_only_disallowed_app_config_vars() -> None:
    blocked = blocked_app_config_env_vars(
        {
            "PATH": "/usr/bin",
            "FILOMESA_DATABASE_PROVISIONING_URL": "postgresql+asyncpg://filomesa:pw@db:5432/filomesa",
            "FILOMESA_AUTH__COOKIE_SECURE": "true",
        }
    )

    assert blocked == ["FILOMESA_AUTH__COOKIE_SECURE"]

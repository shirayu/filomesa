"""Unit tests for test database provisioning URL bootstrap selection."""

from __future__ import annotations

import pytest

from tests.database_bootstrap_urls import (
    DATABASE_PROVISIONING_URL_ENV,
    DATABASE_RUNTIME_URL_ENV,
    require_provisioning_database_url,
    select_test_database_provisioning_url,
)

DEFAULT_URL = "postgresql+asyncpg://filomesa:password@localhost:25432/filomesa"
PROVISIONING_URL = "postgresql+asyncpg://filomesa:password@db:5432/filomesa"
TEST_URL = "postgresql+asyncpg://test_owner:password@db:5432/filomesa"
RUNTIME_URL = "postgresql+asyncpg://filomesa_runtime_app:runtime-password@db:5432/filomesa"


def test_selects_test_specific_url_before_shared_provisioning_url() -> None:
    selected = select_test_database_provisioning_url(
        env={
            "FILOMESA_TEST_DATABASE_URL": TEST_URL,
            DATABASE_PROVISIONING_URL_ENV: PROVISIONING_URL,
        },
        explicit_env="FILOMESA_TEST_DATABASE_URL",
        default_url=DEFAULT_URL,
    )

    assert selected == TEST_URL


def test_selects_shared_provisioning_url_when_test_specific_url_is_unset() -> None:
    selected = select_test_database_provisioning_url(
        env={DATABASE_PROVISIONING_URL_ENV: PROVISIONING_URL, DATABASE_RUNTIME_URL_ENV: RUNTIME_URL},
        explicit_env="FILOMESA_TEST_DATABASE_URL",
        default_url=DEFAULT_URL,
    )

    assert selected == PROVISIONING_URL


def test_rejects_runtime_app_url_as_only_configured_source_without_credentials() -> None:
    with pytest.raises(RuntimeError) as error:
        select_test_database_provisioning_url(
            env={DATABASE_RUNTIME_URL_ENV: RUNTIME_URL},
            explicit_env="FILOMESA_TEST_DATABASE_URL",
            default_url=DEFAULT_URL,
        )

    message = str(error.value)
    assert DATABASE_RUNTIME_URL_ENV in message
    assert "FILOMESA_TEST_DATABASE_URL" in message
    assert DATABASE_PROVISIONING_URL_ENV in message
    assert "filomesa_runtime_app" in message
    assert "runtime-password" not in message


def test_uses_local_default_only_when_no_database_url_environment_is_set() -> None:
    selected = select_test_database_provisioning_url(
        env={},
        explicit_env="FILOMESA_TEST_DATABASE_URL",
        default_url=DEFAULT_URL,
    )

    assert selected == DEFAULT_URL


def test_rejects_runtime_login_passed_as_explicit_provisioning_url_without_credentials() -> None:
    with pytest.raises(RuntimeError) as error:
        require_provisioning_database_url(RUNTIME_URL, source_name="FILOMESA_E2E_DATABASE_URL")

    message = str(error.value)
    assert "FILOMESA_E2E_DATABASE_URL" in message
    assert "filomesa_runtime_app" in message
    assert "runtime-password" not in message

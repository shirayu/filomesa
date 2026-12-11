"""Tests for presentation server factory."""

from __future__ import annotations

from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest

from filomesa.presentation import server_factory
from filomesa.presentation.constants import EnvVar


def test_create_app_factory_loads_runtime_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """The reload factory uses the shared runtime settings loader."""
    database_url = "postgresql+asyncpg://filomesa:password@localhost:5432/app_db"
    monkeypatch.setenv(EnvVar.DATABASE_URL, database_url)
    settings = SimpleNamespace(name="settings")
    cors_settings = SimpleNamespace(dev_frontend_ports=[3000], dev_hosts=["localhost"])
    app_instance = object()
    captured: dict[str, object] = {}

    async def _load_runtime_settings(actual_database_url: str) -> object:
        assert actual_database_url == database_url
        return settings

    def _run_async(coro_factory: Callable[[], Any]) -> Any:
        coroutine = coro_factory()
        coroutine.close()
        return settings

    def _create_app_with_routers(**kwargs: object) -> object:
        captured.update(kwargs)
        return app_instance

    monkeypatch.setattr(server_factory, "load_runtime_settings", _load_runtime_settings)
    monkeypatch.setattr(server_factory, "run_async", _run_async)
    monkeypatch.setattr(server_factory, "parse_cors_from_env", lambda: cors_settings)
    monkeypatch.setattr(server_factory, "create_app_with_routers", _create_app_with_routers)

    result = server_factory.create_app_factory()

    assert result is app_instance
    assert captured["settings"] is settings
    assert captured["cors_settings"] is cors_settings
    assert captured["enable_docs"] is True


def test_create_app_factory_fails_without_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_app_factory should raise a safe configuration error when the URL is not set."""
    monkeypatch.delenv(EnvVar.DATABASE_URL, raising=False)

    from filomesa.domain.errors.codes import ServerErrorCode
    from filomesa.domain.errors.exceptions import AppException

    with pytest.raises(AppException) as error:
        server_factory.create_app_factory()

    assert error.value.error_code is ServerErrorCode.CONFIGURATION_ERROR


def test_create_app_factory_propagates_runtime_settings_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """The reload factory must not fall back when runtime settings fail."""
    from filomesa.domain.errors.codes import ServerErrorCode
    from filomesa.domain.errors.exceptions import AppException

    monkeypatch.setenv(EnvVar.DATABASE_URL, "postgresql+asyncpg://filomesa:password@localhost:5432/app_db")

    def _run_async(coro_factory: Callable[[], Any]) -> Any:
        coroutine = coro_factory()
        coroutine.close()
        raise AppException(ServerErrorCode.CONFIGURATION_ERROR, "boom")

    monkeypatch.setattr(server_factory, "run_async", _run_async)

    with pytest.raises(AppException):
        server_factory.create_app_factory()

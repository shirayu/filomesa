"""Tests for presentation app factory helpers."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup
from filomesa.presentation import app_factory
from filomesa.presentation.constants import EnvVar


def test_create_schema_settings_prefers_explicit_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_schema_settings should use the provided database URL when given."""
    monkeypatch.setenv(EnvVar.DATABASE_URL, "postgresql+asyncpg://filomesa:password@localhost:5432/env_db")

    settings = app_factory.create_schema_settings("postgresql+asyncpg://filomesa:password@localhost:5432/explicit_db")

    assert settings.database.url == "postgresql+asyncpg://filomesa:password@localhost:5432/explicit_db"


def test_create_schema_settings_ignores_ambient_database_url_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Schema settings must keep an explicit URL after a runtime URL file is mounted."""
    url_file = tmp_path / "runtime-url"
    url_file.write_text("postgresql+asyncpg://filomesa:password@localhost:5432/file_db", encoding="utf-8")
    url_file.chmod(0o600)
    monkeypatch.setenv("FILOMESA_DATABASE_URL_FILE", str(url_file))

    settings = app_factory.create_schema_settings("postgresql+asyncpg://filomesa:password@localhost:5432/explicit_db")

    assert settings.database.url == "postgresql+asyncpg://filomesa:password@localhost:5432/explicit_db"


def test_create_schema_settings_ignores_runtime_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """Schema generation must not depend on runtime or bootstrap environment values."""
    monkeypatch.setenv(EnvVar.DATABASE_URL, "postgresql+asyncpg://filomesa:password@localhost:5432/fromenv_db")
    monkeypatch.delenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER")
    monkeypatch.delenv("FILOMESA_STORAGE__BUCKET")

    settings = app_factory.create_schema_settings(None)

    assert settings.database.url == "postgresql+asyncpg://schema.invalid/schema"
    assert settings.auth.refresh_token_hash_pepper.get_secret_value() == "schema-only-placeholder-00000000"
    assert settings.auth.auth_session_token_hash_pepper.get_secret_value() == "schema-only-session-placeholder-0"


def test_parse_cors_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """parse_cors_from_env should parse comma-separated values."""
    monkeypatch.setenv(EnvVar.DEV_FRONTEND_PORTS, "3000, 3001, , 3002")
    monkeypatch.setenv(EnvVar.DEV_HOSTS, "localhost, 127.0.0.1")

    cors = app_factory.parse_cors_from_env()

    assert cors.dev_frontend_ports == [3000, 3001, 3002]
    assert cors.dev_hosts == ["localhost", "127.0.0.1"]


def test_parse_cors_from_strings() -> None:
    """parse_cors_from_strings should parse comma-separated values."""
    cors = app_factory.parse_cors_from_strings("4000,5000", "example.com, 0.0.0.0")

    assert cors.dev_frontend_ports == [4000, 5000]
    assert cors.dev_hosts == ["example.com", "0.0.0.0"]


def test_parse_cors_from_env_without_values(monkeypatch: pytest.MonkeyPatch) -> None:
    """parse_cors_from_env should return empty lists when env vars are missing."""
    monkeypatch.delenv(EnvVar.DEV_FRONTEND_PORTS, raising=False)
    monkeypatch.delenv(EnvVar.DEV_HOSTS, raising=False)

    cors = app_factory.parse_cors_from_env()

    assert cors.dev_frontend_ports == []
    assert cors.dev_hosts == []


def test_parse_cors_from_strings_with_empty_inputs() -> None:
    """parse_cors_from_strings should return empty lists for empty strings."""
    cors = app_factory.parse_cors_from_strings("", "")

    assert cors.dev_frontend_ports == []
    assert cors.dev_hosts == []


def test_create_app_with_routers_wires_create_app(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_app_with_routers should forward configuration to create_app."""
    settings = app_factory.create_schema_settings("postgresql+asyncpg://filomesa:password@localhost:5432/test_db")
    cors = app_factory.CorsSettings(dev_frontend_ports=[3000], dev_hosts=["localhost"])

    app_info = SimpleNamespace(title="title", description="desc", version="0.1.0")
    static_paths = SimpleNamespace()
    routing_config = SimpleNamespace(api_prefixes=("/api",))
    sentinel_app = object()
    captured: dict[str, object] = {}

    def _create_app(**kwargs: object) -> object:
        captured.update(kwargs)
        return sentinel_app

    monkeypatch.setattr(app_factory, "create_app_info", lambda: app_info)
    monkeypatch.setattr(app_factory, "create_static_file_paths", lambda: static_paths)
    monkeypatch.setattr(app_factory, "create_api_routing_config", lambda: routing_config)
    monkeypatch.setattr(app_factory, "create_app", _create_app)

    result = app_factory.create_app_with_routers(settings=settings, cors_settings=cors, enable_docs=True)

    assert result is sentinel_app
    assert captured["settings"] is settings
    assert captured["enable_docs"] is True
    assert captured["dev_hosts"] == ["localhost"]
    assert captured["dev_frontend_ports"] == [3000]
    assert captured["app_info"] is app_info
    assert captured["static_file_paths"] is static_paths
    assert captured["api_routing_config"] is routing_config
    assert captured["router_registrar"] is app_factory.register_all_routers
    assert captured["maintenance_job_registrar"] is app_factory.register_maintenance_jobs
    assert captured["recovery_sweep_runner"] is app_factory.run_startup_recovery_sweep


def test_create_app_with_routers_stores_browser_check_handoff(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = app_factory.create_schema_settings()
    cors = app_factory.CorsSettings(dev_frontend_ports=[], dev_hosts=[])
    sentinel_app = SimpleNamespace(state=SimpleNamespace())
    fake_startup = BrowserCheckFakeStartup(
        upstream_url="http://127.0.0.1:49999/v1",
        provider_id="browser-check-provider",
    )

    def _create_app(**kwargs: object) -> SimpleNamespace:
        del kwargs
        return sentinel_app

    monkeypatch.setattr(app_factory, "create_app", _create_app)

    result = app_factory.create_app_with_routers(
        settings=settings,
        cors_settings=cors,
        browser_check_fake_startup=fake_startup,
    )

    assert result is sentinel_app
    assert sentinel_app.state.browser_check_fake_startup is fake_startup


def test_create_schema_app_registers_routers_and_openapi(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_schema_app should register routers and expose a filtered OpenAPI schema."""
    settings = app_factory.create_schema_settings("postgresql+asyncpg://filomesa:password@localhost:5432/schema_db")
    routing_config = SimpleNamespace(api_prefixes=("/api", "/auth"))
    openapi_payload: dict[str, object] = {"paths": {"/api/status": {}}}

    register_calls: list[object] = []
    seal_calls: list[object] = []

    class _Composition:
        def seal(self) -> None:
            seal_calls.append(self)

    def _register(app: Any) -> _Composition:
        register_calls.append(app)
        return _Composition()

    def _filtered_schema(
        app: Any, prefixes: tuple[str, ...], extra_schema_models: tuple[type, ...] = ()
    ) -> dict[str, object]:
        assert prefixes == routing_config.api_prefixes
        assert extra_schema_models == (
            app_factory.ChatPortableImportDocument,
            app_factory.ModelLoadingStreamEvent,
            app_factory.RunningModelsStreamEvent,
        )
        return openapi_payload

    monkeypatch.setattr(app_factory, "register_all_routers", _register)
    monkeypatch.setattr(app_factory, "create_api_routing_config", lambda: routing_config)
    monkeypatch.setattr("filomesa.infrastructure.openapi.create_filtered_openapi_schema", _filtered_schema)

    app = app_factory.create_schema_app(settings=settings)

    assert app.state.settings is settings
    assert register_calls == [app]
    assert len(seal_calls) == 1
    assert app.openapi() is openapi_payload


def test_create_schema_app_uses_default_settings_when_none(monkeypatch: pytest.MonkeyPatch) -> None:
    """create_schema_app should use default settings when settings parameter is None."""
    routing_config = SimpleNamespace(api_prefixes=("/api",))
    openapi_payload: dict[str, object] = {"paths": {}}

    class _Composition:
        def seal(self) -> None:
            pass

    def _register(app: Any) -> _Composition:
        return _Composition()

    def _filtered_schema(app: Any, prefixes: Any, extra_schema_models: tuple[type, ...] = ()) -> dict[str, object]:
        return openapi_payload

    monkeypatch.setattr(app_factory, "register_all_routers", _register)
    monkeypatch.setattr(app_factory, "create_api_routing_config", lambda: routing_config)
    monkeypatch.setattr("filomesa.infrastructure.openapi.create_filtered_openapi_schema", _filtered_schema)

    app = app_factory.create_schema_app(settings=None)

    assert app.state.settings is not None
    assert app.openapi() is openapi_payload

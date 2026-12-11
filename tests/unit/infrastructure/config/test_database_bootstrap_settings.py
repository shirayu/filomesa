"""Tests for database bootstrap settings."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings


def _load_database_bootstrap_settings() -> DatabaseBootstrapSettings:
    """Load required values through BaseSettings environment sources."""
    return DatabaseBootstrapSettings()  # pyright: ignore[reportCallIssue]


def test_reads_database_url_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """The bootstrap model reads the canonical database environment variable."""
    monkeypatch.setenv("FILOMESA_DATABASE_URL", "postgresql+asyncpg://user:password@db/app")

    settings = _load_database_bootstrap_settings()

    assert settings.database_url == "postgresql+asyncpg://user:password@db/app"


def test_explicit_database_url_has_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    """An explicit db init argument takes priority over the environment."""
    monkeypatch.setenv("FILOMESA_DATABASE_URL", "postgresql+asyncpg://user:password@db/environment")

    settings = DatabaseBootstrapSettings(
        database_url="postgresql+asyncpg://user:password@db/explicit",
    )

    assert settings.database_url == "postgresql+asyncpg://user:password@db/explicit"


def test_from_resolved_url_does_not_reapply_environment_file_source(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A URL resolved before runtime composition must not collide with the ambient URL file."""
    url_file = tmp_path / "runtime-url"
    url_file.write_text("postgresql+asyncpg://runtime:password@db/file", encoding="utf-8")
    url_file.chmod(0o600)
    monkeypatch.setenv("FILOMESA_DATABASE_URL_FILE", str(url_file))

    settings = DatabaseBootstrapSettings.from_resolved_url("postgresql+asyncpg://runtime:password@db/already-resolved")

    assert settings.database_url == "postgresql+asyncpg://runtime:password@db/already-resolved"


def test_from_resolved_url_rejects_an_empty_url() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        DatabaseBootstrapSettings.from_resolved_url("")


def test_rejects_missing_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """A database operation cannot silently connect to a fixed default."""
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)

    with pytest.raises(ValidationError, match="database_url"):
        _load_database_bootstrap_settings()


def test_validation_error_does_not_expose_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """Bootstrap validation errors must not echo database credentials."""
    database_url = "postgresql+asyncpg://user:unique-password@db/app"
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)

    class InvalidDatabaseUrl:
        def __repr__(self) -> str:
            return database_url

    with pytest.raises(ValidationError) as exc_info:
        DatabaseBootstrapSettings.model_validate({"database_url": InvalidDatabaseUrl()})

    error_text = str(exc_info.value)
    assert "input_value" not in error_text
    assert database_url not in error_text


def test_reads_database_url_from_owner_only_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    url_file = tmp_path / "runtime-url"
    url_file.write_text("postgresql+asyncpg://runtime:password@db/app", encoding="utf-8")
    url_file.chmod(0o600)
    monkeypatch.setenv("FILOMESA_DATABASE_URL_FILE", str(url_file))

    settings = _load_database_bootstrap_settings()

    assert settings.database_url == "postgresql+asyncpg://runtime:password@db/app"


def test_rejects_database_url_value_and_file_together(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    url_file = tmp_path / "runtime-url"
    url_file.write_text("postgresql+asyncpg://runtime:password@db/app", encoding="utf-8")
    url_file.chmod(0o600)
    monkeypatch.setenv("FILOMESA_DATABASE_URL", "postgresql+asyncpg://runtime:other@db/app")
    monkeypatch.setenv("FILOMESA_DATABASE_URL_FILE", str(url_file))

    with pytest.raises(ValidationError, match="either a value or a file"):
        _load_database_bootstrap_settings()


def test_database_bootstrap_validator_preserves_non_mapping_validation_input() -> None:
    with pytest.raises(ValidationError):
        DatabaseBootstrapSettings.model_validate(None)

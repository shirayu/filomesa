"""Tests for the operator config-file source behind DatabaseBootstrapSettings."""

from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.bootstrap_settings import CONFIG_FILE_PATH_ENV_VAR, DatabaseBootstrapSettings
from filomesa.infrastructure.config.deployment_config_file import (
    DeploymentConfigFileSource,
    deployment_config_file_path,
    read_owner_only_value,
)

_FILE_DATABASE_URL = "postgresql+asyncpg://user:file-password@db/app"
_ENV_DATABASE_URL = "postgresql+asyncpg://user:env-password@db/app"


def _write_config_file(path: Path, contents: str, *, mode: int = 0o600) -> None:
    path.write_text(contents, encoding="utf-8")
    path.chmod(mode)


def _load_database_bootstrap_settings() -> DatabaseBootstrapSettings:
    return DatabaseBootstrapSettings()  # pyright: ignore[reportCallIssue]


def test_reads_database_url_from_operator_config_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The advanced path can supply the database URL through a TOML file."""
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    config_file = tmp_path / "bootstrap.toml"
    _write_config_file(config_file, f'database_url = "{_FILE_DATABASE_URL}"\n')
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))

    assert _load_database_bootstrap_settings().database_url == _FILE_DATABASE_URL


def test_missing_config_file_is_not_an_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A missing operator file falls through; only the environment is required."""
    monkeypatch.setenv("FILOMESA_DATABASE_URL", _ENV_DATABASE_URL)
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(tmp_path / "does-not-exist.toml"))

    assert _load_database_bootstrap_settings().database_url == _ENV_DATABASE_URL


def test_environment_takes_priority_over_config_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Environment variables outrank the operator config file."""
    config_file = tmp_path / "bootstrap.toml"
    _write_config_file(config_file, f'database_url = "{_FILE_DATABASE_URL}"\n')
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))
    monkeypatch.setenv("FILOMESA_DATABASE_URL", _ENV_DATABASE_URL)

    assert _load_database_bootstrap_settings().database_url == _ENV_DATABASE_URL


def test_explicit_argument_takes_priority_over_config_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """An explicit constructor argument outranks both environment and file."""
    config_file = tmp_path / "bootstrap.toml"
    _write_config_file(config_file, f'database_url = "{_FILE_DATABASE_URL}"\n')
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)

    settings = DatabaseBootstrapSettings(database_url="postgresql+asyncpg://user:explicit-password@db/app")

    assert settings.database_url == "postgresql+asyncpg://user:explicit-password@db/app"


@pytest.mark.parametrize("mode", [0o640, 0o604])
def test_rejects_group_or_world_readable_config_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    mode: int,
) -> None:
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    config_file = tmp_path / "bootstrap.toml"
    _write_config_file(config_file, f'database_url = "{_FILE_DATABASE_URL}"\n', mode=mode)
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))

    with pytest.raises(Exception, match="group or other"):
        _load_database_bootstrap_settings()


def test_rejects_malformed_toml(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    config_file = tmp_path / "bootstrap.toml"
    _write_config_file(config_file, "database_url = not-a-valid-toml-value\n")
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))

    with pytest.raises(Exception, match="not valid TOML"):
        _load_database_bootstrap_settings()


def test_rejects_unknown_config_file_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    config_file = tmp_path / "bootstrap.toml"
    _write_config_file(config_file, f'database_url = "{_FILE_DATABASE_URL}"\nunknown_setting = "value"\n')
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))

    with pytest.raises(Exception, match="unknown_setting"):
        _load_database_bootstrap_settings()


def test_rejects_partial_config_file_missing_database_url(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("FILOMESA_DATABASE_URL", raising=False)
    config_file = tmp_path / "bootstrap.toml"
    _write_config_file(config_file, "")
    monkeypatch.setenv(CONFIG_FILE_PATH_ENV_VAR, str(config_file))

    with pytest.raises(ValidationError, match="database_url"):
        _load_database_bootstrap_settings()


def test_no_config_file_path_configured_only_uses_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(CONFIG_FILE_PATH_ENV_VAR, raising=False)
    monkeypatch.setenv("FILOMESA_DATABASE_URL", _ENV_DATABASE_URL)

    assert _load_database_bootstrap_settings().database_url == _ENV_DATABASE_URL


class _Settings(BaseModel):
    database_url: str = "postgresql+asyncpg://db/app"


def _source(path: Path | None) -> DeploymentConfigFileSource:
    return DeploymentConfigFileSource(_Settings, path)


def test_missing_config_file_contributes_no_values(tmp_path: Path) -> None:
    assert _source(tmp_path / "missing.toml")() == {}
    assert _source(None)() == {}


def test_valid_config_is_loaded_and_field_lookup_is_unused(tmp_path: Path) -> None:
    path = tmp_path / "bootstrap.toml"
    path.write_text('database_url = "postgresql+asyncpg://db/app"\n', encoding="utf-8")
    path.chmod(0o600)

    assert _source(path)() == {"database_url": "postgresql+asyncpg://db/app"}
    assert _source(path).get_field_value(None, "database_url") == (None, "", False)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("database_url = [\n", "not valid TOML"),
        ('unknown = "value"\n', "unknown keys"),
    ],
)
def test_invalid_config_fails_closed(tmp_path: Path, content: str, message: str) -> None:
    path = tmp_path / "bootstrap.toml"
    path.write_text(content, encoding="utf-8")
    path.chmod(0o600)

    with pytest.raises(AppException, match=message) as exc_info:
        _source(path)()

    assert exc_info.value.error_code is ServerErrorCode.CONFIGURATION_ERROR


def test_group_or_world_readable_config_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "bootstrap.toml"
    path.write_text('database_url = "postgresql+asyncpg://db/app"\n', encoding="utf-8")
    path.chmod(0o644)

    with pytest.raises(AppException, match="group or other"):
        _source(path)()


def test_deployment_config_file_path_uses_only_the_named_environment_variable(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.delenv("BOOTSTRAP_CONFIG_PATH", raising=False)
    assert deployment_config_file_path("BOOTSTRAP_CONFIG_PATH") is None

    path = tmp_path / "bootstrap.toml"
    monkeypatch.setenv("BOOTSTRAP_CONFIG_PATH", str(path))
    assert deployment_config_file_path("BOOTSTRAP_CONFIG_PATH") == path


@pytest.mark.parametrize("path_kind", ["missing", "directory", "symlink", "insecure"])
def test_read_owner_only_value_requires_regular_owner_only_file(tmp_path: Path, path_kind: str) -> None:
    path = tmp_path / "value"
    if path_kind == "missing":
        pass
    elif path_kind == "directory":
        path.mkdir()
    elif path_kind == "symlink":
        target = tmp_path / "target"
        target.write_text("secret", encoding="utf-8")
        target.chmod(0o600)
        path.symlink_to(target)
    else:
        path.write_text("secret", encoding="utf-8")
        path.chmod(0o644)

    with pytest.raises(AppException, match="regular owner-only file"):
        read_owner_only_value(path, label="test value")


@pytest.mark.parametrize("contents", ["", "   ", "secret\n"])
def test_read_owner_only_value_rejects_empty_or_trailing_data(tmp_path: Path, contents: str) -> None:
    path = tmp_path / "value"
    path.write_text(contents, encoding="utf-8")
    path.chmod(0o600)

    with pytest.raises(AppException, match="one non-empty value"):
        read_owner_only_value(path, label="test value")


def test_read_owner_only_value_maps_read_errors_without_echoing_contents(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "value"
    path.write_text("secret", encoding="utf-8")
    path.chmod(0o600)

    def fail_read_text(_path: Path, **_: object) -> str:
        raise OSError("read failure")

    monkeypatch.setattr(Path, "read_text", fail_read_text)

    with pytest.raises(AppException, match="could not be read"):
        read_owner_only_value(path, label="test value")

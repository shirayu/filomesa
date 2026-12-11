"""Tests for the permission-checked external storage config source."""

from pathlib import Path

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.storage_config_file import (
    STORAGE_CONFIG_FILE_ENV_VAR,
    StorageConfigFileSource,
)


def _source() -> StorageConfigFileSource:
    return StorageConfigFileSource(EnvironmentSettings)


def test_storage_config_source_without_file_is_empty(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(STORAGE_CONFIG_FILE_ENV_VAR, raising=False)
    assert _source()() == {}
    assert _source().get_field_value(None, "storage") == (None, "", False)

    monkeypatch.setenv(STORAGE_CONFIG_FILE_ENV_VAR, str(tmp_path / "missing.toml"))
    assert _source()() == {}


@pytest.mark.parametrize("path_kind", ["directory", "symlink", "insecure"])
def test_storage_config_source_requires_owner_only_regular_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    path_kind: str,
) -> None:
    path = tmp_path / "storage.toml"
    if path_kind == "directory":
        path.mkdir()
    elif path_kind == "symlink":
        target = tmp_path / "target.toml"
        target.write_text("bucket = 'media'\n", encoding="utf-8")
        target.chmod(0o600)
        path.symlink_to(target)
    else:
        path.write_text("bucket = 'media'\n", encoding="utf-8")
        path.chmod(0o644)
    monkeypatch.setenv(STORAGE_CONFIG_FILE_ENV_VAR, str(path))

    with pytest.raises(AppException, match="regular owner-only file") as exc_info:
        _source()()

    assert exc_info.value.error_code is ServerErrorCode.CONFIGURATION_ERROR


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        ("bucket = [\n", "not valid TOML"),
        ("unknown = 'value'\n", "unknown keys"),
    ],
)
def test_storage_config_source_rejects_unreviewed_payload(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    contents: str,
    message: str,
) -> None:
    path = tmp_path / "storage.toml"
    path.write_text(contents, encoding="utf-8")
    path.chmod(0o600)
    monkeypatch.setenv(STORAGE_CONFIG_FILE_ENV_VAR, str(path))

    with pytest.raises(AppException, match=message):
        _source()()


def test_storage_config_source_resolves_relative_and_absolute_secret_paths(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    path = tmp_path / "storage.toml"
    absolute_secret = tmp_path / "absolute-secret"
    path.write_text(
        f"bucket = 'media'\naccess_key_id_file = 'relative-access'\nsecret_access_key_file = '{absolute_secret}'\n",
        encoding="utf-8",
    )
    path.chmod(0o600)
    monkeypatch.setenv(STORAGE_CONFIG_FILE_ENV_VAR, str(path))

    assert _source()() == {
        "storage": {
            "bucket": "media",
            "access_key_id_file": tmp_path / "relative-access",
            "secret_access_key_file": absolute_secret,
        }
    }

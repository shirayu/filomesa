"""Tests for the shared runtime and standalone storage settings resolver."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from filomesa.infrastructure.config.storage_settings import (
    StorageOnlyEnvironmentSettings,
    map_environment_storage_settings,
    resolve_storage_settings,
)


def _clear_storage_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "FILOMESA_STORAGE__BUCKET",
        "FILOMESA_STORAGE__ENDPOINT_URL",
        "FILOMESA_STORAGE__ACCESS_KEY_ID",
        "FILOMESA_STORAGE__SECRET_ACCESS_KEY",
        "FILOMESA_STORAGE__ACCESS_KEY_ID_FILE",
        "FILOMESA_STORAGE__SECRET_ACCESS_KEY_FILE",
        "FILOMESA_STORAGE__REGION",
        "FILOMESA_STORAGE__PRESIGNED_URL_EXPIRES_SECONDS",
        "FILOMESA_STORAGE_CONFIG_FILE",
    ):
        monkeypatch.delenv(name, raising=False)


def test_storage_only_resolver_uses_config_file_without_database_settings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _clear_storage_environment(monkeypatch)
    config = tmp_path / "storage.toml"
    config.write_text(
        'bucket = "file-bucket"\nendpoint_url = "https://storage.example"\nregion = "us-west-2"\n',
        encoding="utf-8",
    )
    config.chmod(0o600)
    monkeypatch.setenv("FILOMESA_STORAGE_CONFIG_FILE", str(config))

    resolved = resolve_storage_settings()

    assert resolved.bucket == "file-bucket"
    assert resolved.endpoint_url == "https://storage.example"
    assert resolved.region == "us-west-2"
    assert int(resolved.presigned_url_expires_seconds) == 3600


def test_environment_values_override_storage_config_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_storage_environment(monkeypatch)
    config = tmp_path / "storage.toml"
    config.write_text('bucket = "file-bucket"\nendpoint_url = "https://file.example"\n', encoding="utf-8")
    config.chmod(0o600)
    monkeypatch.setenv("FILOMESA_STORAGE_CONFIG_FILE", str(config))
    monkeypatch.setenv("FILOMESA_STORAGE__BUCKET", "environment-bucket")
    monkeypatch.setenv("FILOMESA_STORAGE__ENDPOINT_URL", "https://environment.example")

    resolved = resolve_storage_settings()

    assert resolved.bucket == "environment-bucket"
    assert resolved.endpoint_url == "https://environment.example"


def test_storage_only_settings_reads_owner_only_secret_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _clear_storage_environment(monkeypatch)
    access_key = tmp_path / "access-key"
    secret_key = tmp_path / "secret-key"
    access_key.write_text("access", encoding="utf-8")
    secret_key.write_text("secret", encoding="utf-8")
    access_key.chmod(0o600)
    secret_key.chmod(0o600)
    config = tmp_path / "storage.toml"
    config.write_text(
        'bucket = "file-bucket"\naccess_key_id_file = "access-key"\nsecret_access_key_file = "secret-key"\n',
        encoding="utf-8",
    )
    config.chmod(0o600)
    monkeypatch.setenv("FILOMESA_STORAGE_CONFIG_FILE", str(config))

    resolved = StorageOnlyEnvironmentSettings.model_validate({})

    assert resolved.storage.access_key_id is not None
    assert resolved.storage.access_key_id.get_secret_value() == "access"
    assert resolved.storage.secret_access_key is not None
    assert resolved.storage.secret_access_key.get_secret_value() == "secret"
    assert map_environment_storage_settings(resolved.storage).bucket == "file-bucket"


def test_incomplete_storage_configuration_is_rejected_without_other_runtime_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_storage_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_STORAGE__BUCKET", "bucket")
    monkeypatch.setenv("FILOMESA_STORAGE__ACCESS_KEY_ID", "only-half")

    with pytest.raises(ValidationError):
        resolve_storage_settings()

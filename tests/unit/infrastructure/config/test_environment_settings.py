"""Tests for environment-owned runtime settings."""

from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from filomesa.domain.value_objects.system_config import CookieSameSite, SystemConfig
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.environment_models import EnvironmentAuthSettings
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings, StorageCredentialSource
from filomesa.infrastructure.config.settings_composer import SettingsComposer
from filomesa.infrastructure.config.storage_config_file import STORAGE_CONFIG_FILE_ENV_VAR

_REQUIRED_ENVIRONMENT = {
    "FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER": "test-pepper-00000000000000000000",
    "FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER": "test-session-pepper-000000000000",
    "FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN": "test-runtime-write-token-000000000000000000000",
    "FILOMESA_STORAGE__BUCKET": "media",
}


def _set_required_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in _REQUIRED_ENVIRONMENT.items():
        monkeypatch.setenv(name, value)


def _load_environment_settings() -> EnvironmentSettings:
    """Load required values through BaseSettings environment sources."""
    return EnvironmentSettings()  # pyright: ignore[reportCallIssue]


def test_reads_runtime_environment_and_applies_safe_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Environment input parsing is independent from database-owned settings."""
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "/opt/filomesa/presets")

    settings = _load_environment_settings()

    assert settings.auth.cookie_secure is False
    assert settings.auth.cookie_same_site is CookieSameSite.LAX
    assert settings.auth.refresh_token_expire_seconds == 2_592_000
    assert settings.auth.refresh_token_hash_pepper.get_secret_value() == "test-pepper-00000000000000000000"
    assert settings.auth.auth_session_token_hash_pepper.get_secret_value() == "test-session-pepper-000000000000"
    assert settings.storage.bucket == "media"
    assert settings.storage.region == "auto"
    assert settings.storage.presigned_url_expires_seconds == 3600
    assert settings.runtime_write.epoch_token.get_secret_value().startswith("test-runtime-write-token-")
    assert settings.maintenance.enabled is False
    assert settings.maintenance.cleanup_old_sessions.interval_seconds == 3600
    assert settings.workflow_presets_dir == Path("/opt/filomesa/presets")


def test_reads_optional_media_transform_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_MEDIA_TRANSFORM_ENDPOINT", "http://media-transform:41001")

    settings = _load_environment_settings()

    assert str(settings.media_transform_endpoint) == "http://media-transform:41001/"


def test_legacy_maintenance_execution_environment_values_are_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Legacy execution env vars do not override database-owned defaults."""
    _set_required_environment(monkeypatch)
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", raising=False)
    legacy_values = {
        "FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__BATCH_LIMIT": "901",
        "FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__RETENTION_DAYS": "902",
        "FILOMESA_MAINTENANCE__CLEANUP_EXPIRED_PENDING_MEDIA__PENDING_RETENTION_SECONDS": "903",
        "FILOMESA_MAINTENANCE__CLEANUP_EXPIRED_PENDING_MEDIA__PAGE_LIMIT": "904",
        "FILOMESA_MAINTENANCE__CLEANUP_EXPIRED_PENDING_MEDIA__EXPIRED_PENDING_WARNING_THRESHOLD": "905",
        "FILOMESA_MAINTENANCE__SCAN_MEDIA_INTEGRITY__SCAN_MAX_PAGES": "906",
        "FILOMESA_MAINTENANCE__SCAN_MEDIA_INTEGRITY__PAGE_LIMIT": "907",
        "FILOMESA_MAINTENANCE__CLEANUP_ORPHANED_MEDIA__CANDIDATE_PAGE_LIMIT": "908",
        "FILOMESA_MAINTENANCE__CLEANUP_ORPHANED_MEDIA__CLAIM_BATCH_LIMIT": "909",
        "FILOMESA_MAINTENANCE__CLEANUP_ORPHANED_MEDIA__CLAIM_RETRY_SECONDS": "910",
        "FILOMESA_MAINTENANCE__CLEANUP_ORPHANED_MEDIA__ORPHANED_WARNING_THRESHOLD": "911",
        "FILOMESA_MAINTENANCE__CLEANUP_EXPIRED_TEMPORARY_ASSETS__BATCH_SIZE": "912",
        "FILOMESA_MAINTENANCE__CLEANUP_EXPIRED_BROWSER_CHECK_USERS__BATCH_SIZE": "913",
    }
    for name, value in legacy_values.items():
        monkeypatch.setenv(name, value)

    environment = _load_environment_settings()
    settings = SettingsComposer().compose(
        SystemConfig(),
        environment,
        DatabaseBootstrapSettings.from_resolved_url("postgresql+asyncpg://test:test@localhost/filomesa"),
    )

    assert settings.maintenance_execution.model_dump(mode="json") == {
        "cleanup_old_sessions": {"batch_limit": 100, "retention_days": None},
        "cleanup_expired_pending_media": {
            "pending_retention_seconds": 86_400,
            "page_limit": 100,
            "expired_pending_warning_threshold": 10,
        },
        "scan_media_integrity": {"scan_max_pages": None, "page_limit": 100},
        "cleanup_orphaned_media": {
            "candidate_page_limit": 100,
            "claim_batch_limit": 200,
            "claim_retry_seconds": 900,
            "orphaned_warning_threshold": 10,
        },
        "cleanup_expired_temporary_assets": {"batch_size": 200},
        "cleanup_expired_browser_check_users": {"batch_size": 100},
        "cleanup_expired_runtime_records": {
            "batch_limit": 500,
            "device_info_retention_days": None,
            "model_lease_retention_days": None,
            "auth_session_retention_days": None,
        },
    }
    assert settings.chat_streaming.abort_persist_timeout_seconds == 5


def test_reads_auth_and_runtime_secrets_from_owner_only_files(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _set_required_environment(monkeypatch)
    refresh_file = tmp_path / "refresh-pepper"
    session_file = tmp_path / "session-pepper"
    epoch_file = tmp_path / "epoch-token"
    values = {
        refresh_file: "file-refresh-pepper-000000000000000000000000",
        session_file: "file-session-pepper-000000000000000000000000",
        epoch_file: "file-epoch-token-000000000000000000000000000000",
    }
    for path, value in values.items():
        path.write_text(value, encoding="utf-8")
        path.chmod(0o600)
    monkeypatch.delenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER")
    monkeypatch.delenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER")
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER_FILE", str(refresh_file))
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER_FILE", str(session_file))
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", str(epoch_file))

    settings = _load_environment_settings()

    refresh_pepper = settings.auth.refresh_token_hash_pepper
    session_pepper = settings.auth.auth_session_token_hash_pepper
    assert refresh_pepper is not None
    assert session_pepper is not None
    assert refresh_pepper.get_secret_value() == values[refresh_file]
    assert session_pepper.get_secret_value() == values[session_file]
    assert settings.runtime_write.epoch_token.get_secret_value() == values[epoch_file]


def test_rejects_non_ascii_runtime_write_epoch_token(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", "x" * 42 + chr(0xE9))

    with pytest.raises(ValidationError, match="epoch_token"):
        _load_environment_settings()


def test_legacy_chat_streaming_abort_persist_timeout_environment_value_is_ignored(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The retired environment variable is ignored after the ownership move."""
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_CHAT_STREAMING__ABORT_PERSIST_TIMEOUT_SECONDS", "2")

    settings = _load_environment_settings()

    assert "chat_streaming" not in settings.model_dump()


def test_rejects_missing_refresh_token_hash_pepper(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refresh token hashing cannot fall back to a legacy signing key."""
    _set_required_environment(monkeypatch)
    monkeypatch.delenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER")

    with pytest.raises(ValidationError, match="auth"):
        _load_environment_settings()


def test_rejects_missing_auth_session_token_hash_pepper(monkeypatch: pytest.MonkeyPatch) -> None:
    """Auth session token hashing requires an explicit environment pepper."""
    _set_required_environment(monkeypatch)
    monkeypatch.delenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER")

    with pytest.raises(ValidationError, match="auth"):
        _load_environment_settings()


def test_rejects_matching_token_hash_peppers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Refresh and auth session token hashes require independently generated peppers."""
    _set_required_environment(monkeypatch)
    pepper = "shared-token-pepper-000000000000"
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", pepper)
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", pepper)

    with pytest.raises(ValidationError, match="must be different"):
        _load_environment_settings()


def test_environment_secret_file_resolver_rejects_value_and_file_together(tmp_path: Path) -> None:
    refresh_file = tmp_path / "refresh-pepper"
    refresh_file.write_text("file-refresh-pepper-000000000000000000000000", encoding="utf-8")
    refresh_file.chmod(0o600)

    with pytest.raises(ValidationError, match="either a value or a file"):
        EnvironmentAuthSettings.model_validate(
            {
                "refresh_token_hash_pepper": "inline-refresh-pepper-000000000000000000",
                "auth_session_token_hash_pepper": "session-pepper-00000000000000000000",
                "refresh_token_hash_pepper_file": refresh_file,
            }
        )


def test_environment_secret_file_resolver_rejects_non_mapping_input() -> None:
    with pytest.raises(ValidationError):
        EnvironmentAuthSettings.model_validate(None)


def test_rejects_missing_storage_bucket(monkeypatch: pytest.MonkeyPatch) -> None:
    """S3 storage always requires an explicit bucket."""
    _set_required_environment(monkeypatch)
    monkeypatch.delenv("FILOMESA_STORAGE__BUCKET")

    with pytest.raises(ValidationError, match="bucket"):
        _load_environment_settings()


def test_s3_does_not_require_static_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """S3 supports role credentials but always requires a bucket."""
    _set_required_environment(monkeypatch)
    monkeypatch.delenv("FILOMESA_STORAGE__ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("FILOMESA_STORAGE__SECRET_ACCESS_KEY", raising=False)

    settings = _load_environment_settings()

    assert settings.storage.bucket == "media"
    assert settings.storage.access_key_id is None
    assert settings.storage.secret_access_key is None
    assert settings.storage.credential_source is StorageCredentialSource.CHAIN


def test_reads_external_s3_settings_and_credentials_from_owner_only_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _set_required_environment(monkeypatch)
    access_file = tmp_path / "access"
    secret_file = tmp_path / "secret"
    access_file.write_text("file-access", encoding="utf-8")
    secret_file.write_text("file-secret", encoding="utf-8")
    access_file.chmod(0o600)
    secret_file.chmod(0o600)
    config_file = tmp_path / "storage.toml"
    config_file.write_text(
        "bucket = 'external-media'\n"
        "endpoint_url = 'https://s3.example.test'\nregion = 'us-east-1'\n"
        "access_key_id_file = 'access'\nsecret_access_key_file = 'secret'\n",
        encoding="utf-8",
    )
    config_file.chmod(0o600)
    monkeypatch.delenv("FILOMESA_STORAGE__BUCKET")
    monkeypatch.setenv(STORAGE_CONFIG_FILE_ENV_VAR, str(config_file))

    settings = _load_environment_settings()

    assert settings.storage.bucket == "external-media"
    assert settings.storage.endpoint_url == "https://s3.example.test"
    access_key_id = settings.storage.access_key_id
    secret_access_key = settings.storage.secret_access_key
    assert access_key_id is not None
    assert secret_access_key is not None
    assert access_key_id.get_secret_value() == "file-access"
    assert secret_access_key.get_secret_value() == "file-secret"
    assert settings.storage.credential_source is StorageCredentialSource.FILE


def test_static_s3_credentials_select_static_credential_source() -> None:
    settings = EnvironmentStorageSettings(
        bucket="media",
        access_key_id=SecretStr("access-key"),
        secret_access_key=SecretStr("secret-key"),
    )

    assert settings.credential_source is StorageCredentialSource.STATIC


def test_rejects_mixing_static_and_file_s3_credentials(tmp_path: Path) -> None:
    access_file = tmp_path / "access"
    secret_file = tmp_path / "secret"
    access_file.write_text("file-access", encoding="utf-8")
    secret_file.write_text("file-secret", encoding="utf-8")
    access_file.chmod(0o600)
    secret_file.chmod(0o600)

    with pytest.raises(ValidationError, match="either secret files or static values"):
        EnvironmentStorageSettings(
            bucket="media",
            access_key_id=SecretStr("inline-access"),
            access_key_id_file=access_file,
            secret_access_key_file=secret_file,
        )


@pytest.mark.parametrize("file_state", ["missing", "symlink", "insecure", "empty", "newline"])
def test_storage_secret_files_fail_closed(tmp_path: Path, file_state: str) -> None:
    access_file = tmp_path / "access"
    secret_file = tmp_path / "secret"
    if file_state == "missing":
        pass
    elif file_state == "symlink":
        target = tmp_path / "target"
        target.write_text("access", encoding="utf-8")
        target.chmod(0o600)
        access_file.symlink_to(target)
        secret_file.write_text("secret", encoding="utf-8")
        secret_file.chmod(0o600)
    else:
        contents = {
            "insecure": "access",
            "empty": "",
            "newline": "access\n",
        }[file_state]
        access_file.write_text(contents, encoding="utf-8")
        access_file.chmod(0o644 if file_state == "insecure" else 0o600)
        secret_file.write_text("secret", encoding="utf-8")
        secret_file.chmod(0o600)

    with pytest.raises(ValidationError, match="S3 secret file"):
        EnvironmentStorageSettings(
            bucket="media",
            access_key_id_file=access_file,
            secret_access_key_file=secret_file,
        )


def test_storage_environment_values_take_priority_over_config_file(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    _set_required_environment(monkeypatch)
    config_file = tmp_path / "storage.toml"
    config_file.write_text("bucket = 'file-bucket'\n", encoding="utf-8")
    config_file.chmod(0o600)
    monkeypatch.setenv(STORAGE_CONFIG_FILE_ENV_VAR, str(config_file))

    settings = _load_environment_settings()

    assert settings.storage.bucket == "media"


def test_rejects_partial_storage_secret_file_source(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _set_required_environment(monkeypatch)
    access_file = tmp_path / "access"
    access_file.write_text("file-access", encoding="utf-8")
    access_file.chmod(0o600)
    monkeypatch.setenv("FILOMESA_STORAGE__ACCESS_KEY_ID_FILE", str(access_file))
    monkeypatch.delenv("FILOMESA_STORAGE__SECRET_ACCESS_KEY_FILE", raising=False)

    with pytest.raises(ValidationError, match="provided together"):
        _load_environment_settings()


def test_rejects_inline_credentials_in_storage_config_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _set_required_environment(monkeypatch)
    config_file = tmp_path / "storage.toml"
    config_file.write_text("access_key_id = 'inline-access'\n", encoding="utf-8")
    config_file.chmod(0o600)
    monkeypatch.setenv(STORAGE_CONFIG_FILE_ENV_VAR, str(config_file))

    with pytest.raises(Exception, match="unknown keys"):
        _load_environment_settings()


def test_empty_optional_s3_values_are_treated_as_omitted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Compose may forward empty optional values without disabling role credentials."""
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_STORAGE__ENDPOINT_URL", "")
    monkeypatch.setenv("FILOMESA_STORAGE__ACCESS_KEY_ID", "")
    monkeypatch.setenv("FILOMESA_STORAGE__SECRET_ACCESS_KEY", "")

    settings = _load_environment_settings()

    assert settings.storage.endpoint_url is None
    assert settings.storage.access_key_id is None
    assert settings.storage.secret_access_key is None


def test_rejects_incomplete_s3_static_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Static S3 credentials are optional, but cannot be supplied partially."""
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_STORAGE__ACCESS_KEY_ID", "access-key")
    monkeypatch.delenv("FILOMESA_STORAGE__SECRET_ACCESS_KEY", raising=False)

    with pytest.raises(ValidationError, match="provided together"):
        _load_environment_settings()


def test_validation_error_does_not_expose_environment_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid environment settings must be safe to include in startup logs."""
    pepper = "unique-refresh-token-pepper-0000"
    access_key = "unique-storage-access-key"
    secret_key = "unique-storage-secret-key"
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", pepper)
    monkeypatch.setenv("FILOMESA_STORAGE__ACCESS_KEY_ID", access_key)
    monkeypatch.setenv("FILOMESA_STORAGE__SECRET_ACCESS_KEY", secret_key)
    monkeypatch.setenv("FILOMESA_STORAGE__PRESIGNED_URL_EXPIRES_SECONDS", "0")

    with pytest.raises(ValidationError) as exc_info:
        _load_environment_settings()

    error_text = str(exc_info.value)
    assert "input_value" not in error_text
    assert pepper not in error_text
    assert access_key not in error_text
    assert secret_key not in error_text


def test_rejects_insecure_same_site_none_cookie(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cookie validation runs within environment input parsing."""
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SAME_SITE", "none")

    with pytest.raises(ValidationError, match="SameSite=None"):
        _load_environment_settings()


def test_explicit_insecure_media_setting_remains_optional(monkeypatch: pytest.MonkeyPatch) -> None:
    """The composer can distinguish an override from an unset derived value."""
    _set_required_environment(monkeypatch)
    monkeypatch.delenv("FILOMESA_SECURITY_HEADERS__ALLOW_INSECURE_MEDIA_HTTP", raising=False)

    derived_settings = _load_environment_settings()
    assert derived_settings.security_headers.allow_insecure_media_http is None

    monkeypatch.setenv("FILOMESA_SECURITY_HEADERS__ALLOW_INSECURE_MEDIA_HTTP", "true")
    explicit_settings = _load_environment_settings()
    assert explicit_settings.security_headers.allow_insecure_media_http is True


def test_ignores_database_owned_environment_variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Database-owned legacy overrides do not enter the environment input model."""
    _set_required_environment(monkeypatch)
    monkeypatch.setenv("FILOMESA_API__HOST", "environment-host")
    monkeypatch.setenv("FILOMESA_CORS__ORIGINS", '["https://environment.example"]')
    monkeypatch.setenv("FILOMESA_LLM_PROVIDER__BASE_URL", "https://environment.example/v1")
    monkeypatch.setenv("FILOMESA_LOGGING__LEVEL", "DEBUG")

    settings = _load_environment_settings()
    payload = settings.model_dump()

    # api (host/port) is now environment-owned; FILOMESA_API__HOST is accepted
    assert payload["api"]["host"] == "environment-host"
    # CORS, LLM provider, logging remain DB-owned — not in EnvironmentSettings
    assert "cors" not in payload
    assert "llm_provider" not in payload
    assert "logging" not in payload

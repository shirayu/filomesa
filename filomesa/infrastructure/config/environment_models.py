"""Input models for environment-owned runtime settings."""

from enum import StrEnum
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, Field, SecretStr, ValidationError, model_validator
from pydantic_core import PydanticCustomError

from filomesa.domain.constants import ExportSettingsDefaults, SecuritySettings
from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds
from filomesa.domain.value_objects.model_lease import MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE
from filomesa.domain.value_objects.system_config import CookieSameSite
from filomesa.infrastructure.config.bounded_offload import (
    IMAGE_TRANSFORMER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
    IMAGE_TRANSFORMER_DEFAULT_MAX_WORKERS,
    IMAGE_TRANSFORMER_DEFAULT_QUEUE_LIMIT,
    IMAGE_TRANSFORMER_DEFAULT_TRANSFORM_TIMEOUT_SECONDS,
    PASSWORD_HASHER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS,
    PASSWORD_HASHER_DEFAULT_CALL_TIMEOUT_SECONDS,
    PASSWORD_HASHER_DEFAULT_MAX_WORKERS,
    PASSWORD_HASHER_DEFAULT_QUEUE_LIMIT,
)
from filomesa.infrastructure.config.deployment_config_file import read_owner_only_value
from filomesa.infrastructure.config.maintenance import DEFAULT_SHUTDOWN_GRACE_SECONDS
from filomesa.infrastructure.config.runtime_write import RuntimeWriteEpochToken


class Environment(StrEnum):
    """Closed server environment vocabulary used by public diagnostics."""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"


class EnvironmentAuthValidationError(StrEnum):
    """Structured identities emitted by environment authentication validators."""

    COOKIE_SAME_SITE_NONE_REQUIRES_SECURE = "cookie_same_site_none_requires_secure"


class EnvironmentApiSettings(BaseModel):
    """Environment-owned server binding input."""

    host: str = "0.0.0.0"  # noqa: S104
    port: int = Field(default=41000, ge=1, le=65535)


class EnvironmentAuthSettings(BaseModel):
    """Environment-owned authentication input."""

    cookie_secure: bool = True
    cookie_same_site: CookieSameSite = CookieSameSite.LAX
    cookie_domain: str | None = None
    refresh_token_expire_seconds: DurationSeconds = Field(
        default=SecuritySettings.REFRESH_TOKEN_EXPIRE_SECONDS,
        gt=0,
    )
    refresh_token_hash_pepper: SecretStr = Field(min_length=32)
    auth_session_token_hash_pepper: SecretStr = Field(min_length=32)
    refresh_token_hash_pepper_file: Path | None = None
    auth_session_token_hash_pepper_file: Path | None = None

    @model_validator(mode="before")
    @classmethod
    def resolve_secret_files(cls, data: object) -> object:
        return _resolve_secret_file_fields(
            data,
            (
                ("refresh_token_hash_pepper", "refresh_token_hash_pepper_file"),
                ("auth_session_token_hash_pepper", "auth_session_token_hash_pepper_file"),
            ),
        )

    @model_validator(mode="after")
    def validate_cookie_security(self) -> Self:
        """Reject cookie combinations that browsers do not accept."""
        if self.cookie_same_site is CookieSameSite.NONE and not self.cookie_secure:
            raise PydanticCustomError(
                "cookie_same_site_none_requires_secure",
                "SameSite=None requires cookie_secure=True",
            )
        return self

    @model_validator(mode="after")
    def validate_distinct_token_peppers(self) -> Self:
        """Require independent peppers for separately scoped token hashes."""
        if self.refresh_token_hash_pepper.get_secret_value() == self.auth_session_token_hash_pepper.get_secret_value():
            raise ValueError("refresh_token_hash_pepper and auth_session_token_hash_pepper must be different")
        return self

    @model_validator(mode="after")
    def validate_cookie_domain(self) -> Self:
        """Reject domain values that cannot be a valid cookie Domain attribute.

        This is a mechanical, closed check (non-empty, at least one dot, at least
        two labels) rather than a full public suffix list match: the repository
        has no PSL dependency, and full validity checking is an operator
        responsibility documented in the website's deployment operations guide.
        """
        if self.cookie_domain is None:
            return self
        value = self.cookie_domain.strip()
        if not value:
            raise ValueError("cookie_domain must not be empty when set")
        labels = [label for label in value.lstrip(".").split(".") if label]
        if "." not in value or len(labels) < 2:
            raise ValueError("cookie_domain must contain at least two labels, e.g. '.example.com'")
        return self


def is_cookie_security_validation_error(error: BaseException) -> bool:
    """Identify only the auth cookie-combination validator failure."""
    if not isinstance(error, ValidationError):
        return False
    return any(
        item["type"] == EnvironmentAuthValidationError.COOKIE_SAME_SITE_NONE_REQUIRES_SECURE.value
        and item["loc"] == ("auth",)
        for item in error.errors(include_url=False)
    )


class EnvironmentSecurityHeaderSettings(BaseModel):
    """Environment-owned security header input."""

    allow_insecure_media_http: bool | None = None
    hsts_enabled: bool = False


class EnvironmentRuntimeWriteSettings(BaseModel):
    """Environment-owned secret for protected runtime transactions."""

    epoch_token: RuntimeWriteEpochToken
    epoch_token_file: Path | None = None

    @model_validator(mode="before")
    @classmethod
    def resolve_secret_file(cls, data: object) -> object:
        return _resolve_secret_file_fields(data, (("epoch_token", "epoch_token_file"),))


def _resolve_secret_file_fields(data: Any, fields: tuple[tuple[str, str], ...]) -> Any:
    if not hasattr(data, "items"):
        return data
    resolved: dict[str, Any] = {}
    items: Any = data.items()
    for key, value in items:
        resolved[str(key)] = value
    for value_key, file_key in fields:
        file_path = resolved.get(file_key)
        if not file_path:
            continue
        if resolved.get(value_key) is not None:
            raise ValueError(f"{value_key} must use either a value or a file, not both")
        resolved[value_key] = read_owner_only_value(Path(file_path), label=file_key)
    return resolved


class EnvironmentCleanupOldSessionsJobSettings(BaseModel):
    """Environment input for old session cleanup."""

    enabled: bool = False
    interval_seconds: DurationSeconds = Field(default=3600, gt=0)
    startup_delay_seconds: DurationSeconds = Field(default=60, ge=0)
    timeout_seconds: DurationSeconds = Field(default=300, gt=0)


class EnvironmentImageTransformerSettings(BaseModel):
    """Environment input for the bounded image transformation service."""

    max_workers: int = Field(default=IMAGE_TRANSFORMER_DEFAULT_MAX_WORKERS, gt=0)
    queue_limit: int = Field(default=IMAGE_TRANSFORMER_DEFAULT_QUEUE_LIMIT, ge=0)
    acquire_timeout: float = Field(default=IMAGE_TRANSFORMER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS, gt=0)
    transform_timeout: float = Field(default=IMAGE_TRANSFORMER_DEFAULT_TRANSFORM_TIMEOUT_SECONDS, gt=0)


class EnvironmentPasswordHasherSettings(BaseModel):
    """Environment input for the bounded async password hash/verify offload service."""

    max_workers: int = Field(default=PASSWORD_HASHER_DEFAULT_MAX_WORKERS, gt=0)
    queue_limit: int = Field(default=PASSWORD_HASHER_DEFAULT_QUEUE_LIMIT, ge=0)
    acquire_timeout: float = Field(default=PASSWORD_HASHER_DEFAULT_ACQUIRE_TIMEOUT_SECONDS, gt=0)
    call_timeout: float = Field(default=PASSWORD_HASHER_DEFAULT_CALL_TIMEOUT_SECONDS, gt=0)


class EnvironmentCleanupExpiredPendingMediaJobSettings(BaseModel):
    """Environment input for expired pending media cleanup."""

    enabled: bool = True
    interval_seconds: DurationSeconds = Field(default=4 * 3600, gt=0)
    startup_delay_seconds: DurationSeconds = Field(default=2 * 60, ge=0)
    timeout_seconds: DurationSeconds = Field(default=5 * 60, gt=0)


class EnvironmentScanMediaIntegrityJobSettings(BaseModel):
    """Environment input for media integrity scans."""

    enabled: bool = True
    interval_seconds: DurationSeconds = Field(default=24 * 3600, gt=0)
    startup_delay_seconds: DurationSeconds = Field(default=5 * 60, ge=0)
    timeout_seconds: DurationSeconds = Field(default=30 * 60, gt=0)


class EnvironmentCleanupOrphanedMediaJobSettings(BaseModel):
    """Environment input for DB-driven orphaned media asset cleanup.

    interval_seconds is a poll cadence, not a deletion completion deadline.
    """

    enabled: bool = True
    interval_seconds: DurationSeconds = Field(default=10 * 60, gt=0)
    startup_delay_seconds: DurationSeconds = Field(default=10 * 60, ge=0)
    timeout_seconds: DurationSeconds = Field(default=5 * 60, gt=0)


class EnvironmentCleanupExpiredTemporaryAssetsJobSettings(BaseModel):
    """Environment input for DB-driven expired temporary media asset cleanup."""

    enabled: bool = True
    interval_seconds: DurationSeconds = Field(default=4 * 3600, gt=0)
    startup_delay_seconds: DurationSeconds = Field(default=3 * 60, ge=0)
    timeout_seconds: DurationSeconds = Field(default=10 * 60, gt=0)


class EnvironmentCleanupExpiredBrowserCheckUsersJobSettings(BaseModel):
    """Environment input for expired browser-check user cleanup."""

    enabled: bool = True
    interval_seconds: DurationSeconds = Field(default=4 * 3600, gt=0)
    startup_delay_seconds: DurationSeconds = Field(default=3 * 60, ge=0)
    timeout_seconds: DurationSeconds = Field(default=10 * 60, gt=0)


class EnvironmentModelLeaseSchedulerJobSettings(BaseModel):
    """Environment input for the backend model lease keep-alive scheduler."""

    enabled: bool = True
    interval_seconds: DurationSeconds = Field(
        default=int(MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE.total_seconds()), gt=0
    )
    startup_delay_seconds: DurationSeconds = Field(default=30, ge=0)
    timeout_seconds: DurationSeconds = Field(default=30, gt=0)


class EnvironmentExportSettings(BaseModel):
    """Environment-owned chat archive transfer input."""

    zip_max_sessions: int = Field(default=ExportSettingsDefaults.ZIP_MAX_SESSIONS, gt=0)
    zip_max_media_total_bytes: ByteSize = Field(
        default=ExportSettingsDefaults.ZIP_MAX_MEDIA_TOTAL_BYTES,
        gt=0,
    )
    zip_import_max_archive_bytes: ByteSize = Field(
        default=ExportSettingsDefaults.ZIP_IMPORT_MAX_ARCHIVE_BYTES,
        gt=0,
    )
    zip_import_max_uncompressed_bytes: ByteSize = Field(
        default=ExportSettingsDefaults.ZIP_IMPORT_MAX_UNCOMPRESSED_BYTES,
        gt=0,
    )
    zip_import_max_members: int = Field(default=ExportSettingsDefaults.ZIP_IMPORT_MAX_MEMBERS, gt=0)


class EnvironmentMaintenanceSettings(BaseModel):
    """Environment-owned maintenance input."""

    enabled: bool = True
    shutdown_grace_seconds: DurationSeconds = Field(default=DEFAULT_SHUTDOWN_GRACE_SECONDS, ge=0)
    export_job_heartbeat_interval_seconds: DurationSeconds = Field(default=30, gt=0)
    export_job_stale_after_seconds: DurationSeconds = Field(default=180, gt=0)
    image_transformer: EnvironmentImageTransformerSettings = Field(default_factory=EnvironmentImageTransformerSettings)
    password_hasher: EnvironmentPasswordHasherSettings = Field(default_factory=EnvironmentPasswordHasherSettings)
    cleanup_old_sessions: EnvironmentCleanupOldSessionsJobSettings = Field(
        default_factory=EnvironmentCleanupOldSessionsJobSettings
    )
    cleanup_expired_pending_media: EnvironmentCleanupExpiredPendingMediaJobSettings = Field(
        default_factory=EnvironmentCleanupExpiredPendingMediaJobSettings
    )
    scan_media_integrity: EnvironmentScanMediaIntegrityJobSettings = Field(
        default_factory=EnvironmentScanMediaIntegrityJobSettings
    )
    cleanup_orphaned_media: EnvironmentCleanupOrphanedMediaJobSettings = Field(
        default_factory=EnvironmentCleanupOrphanedMediaJobSettings
    )
    cleanup_expired_temporary_assets: EnvironmentCleanupExpiredTemporaryAssetsJobSettings = Field(
        default_factory=EnvironmentCleanupExpiredTemporaryAssetsJobSettings
    )
    cleanup_expired_browser_check_users: EnvironmentCleanupExpiredBrowserCheckUsersJobSettings = Field(
        default_factory=EnvironmentCleanupExpiredBrowserCheckUsersJobSettings
    )
    model_lease_scheduler: EnvironmentModelLeaseSchedulerJobSettings = Field(
        default_factory=EnvironmentModelLeaseSchedulerJobSettings
    )

    @model_validator(mode="after")
    def validate_export_job_stale_window(self) -> Self:
        if self.export_job_stale_after_seconds <= max(
            3 * self.export_job_heartbeat_interval_seconds,
            self.shutdown_grace_seconds,
        ):
            raise ValueError("export job stale window must exceed heartbeat and shutdown windows")
        return self

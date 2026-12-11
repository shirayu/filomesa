"""Admin request schemas."""

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator, model_validator

from filomesa.domain.constants import UserSettings
from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds, MediaAssetId, OrphanCandidateId
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.system_config import (
    ApiKeyUpdateMode,
    ChatStreamingSettings,
    LiteLLMCatalogSettings,
    MediaSettings,
    SystemMediaCleanupPolicy,
)
from filomesa.infrastructure.database.models import UserRole
from filomesa.presentation.schemas.requests.password import add_password_pattern_to_string_schema
from filomesa.usecase.media.admin_media_models import (
    DEFAULT_ADMIN_MEDIA_LIST_LIMIT,
    DEFAULT_ORPHAN_GRACE_SECONDS,
    DEFAULT_ORPHAN_SCAN_MAX_PAGES,
    MAX_ADMIN_MEDIA_OPERATION_ITEMS,
)


class CreateUserRequest(BaseModel):
    """Request schema for creating a user."""

    username: str = Field(
        min_length=UserSettings.MIN_USERNAME_LENGTH, max_length=UserSettings.MAX_USERNAME_LENGTH, description="Username"
    )
    email: EmailStr | None = Field(default=None, description="Email address")
    password: SecretStr = Field(
        min_length=UserSettings.MIN_PASSWORD_LENGTH,
        max_length=UserSettings.MAX_PASSWORD_LENGTH,
        json_schema_extra=add_password_pattern_to_string_schema,
        description="Password",
    )
    role: UserRole = Field(default=UserRole.USER, description="User role")
    expires_at: datetime | None = Field(default=None, description="Account expiration time")

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username using domain entity validation."""
        from filomesa.domain.entities.user import User

        try:
            return User.validate_username(v)
        except ValueError as e:
            raise ValueError(str(e)) from e

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: EmailStr | None) -> EmailStr | None:
        """Validate email using domain entity validation."""
        from filomesa.domain.entities.user import User

        try:
            return User.validate_email(v)
        except ValueError as e:
            raise ValueError(str(e)) from e

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: SecretStr) -> SecretStr:
        """Validate password using domain entity validation."""
        from filomesa.domain.entities.user import User

        try:
            User.validate_password_strength(v.get_secret_value())
            return v
        except ValueError as e:
            raise ValueError(str(e)) from e


class UpdateUserRequest(BaseModel):
    """Request schema for updating a user."""

    model_config = ConfigDict(extra="forbid")

    username: str | None = Field(
        default=None,
        min_length=UserSettings.MIN_USERNAME_LENGTH,
        max_length=UserSettings.MAX_USERNAME_LENGTH,
        description="Username",
    )
    email: EmailStr | None = Field(default=None, description="Email address")
    role: UserRole | None = Field(default=None, description="User role")
    is_active: bool | None = Field(default=None, description="User active status")
    expires_at: datetime | None = Field(default=None, description="Account expiration time")

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str | None) -> str | None:
        """Validate username using domain entity validation."""
        if v is None:
            return v

        from filomesa.domain.entities.user import User

        try:
            return User.validate_username(v)
        except ValueError as e:
            raise ValueError(str(e)) from e

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: EmailStr | None) -> EmailStr | None:
        """Validate email using domain entity validation."""
        from filomesa.domain.entities.user import User

        try:
            return User.validate_email(v)
        except ValueError as e:
            raise ValueError(str(e)) from e


class ResetUserPasswordRequest(BaseModel):
    """Request schema for resetting an admin-managed user's password."""

    model_config = ConfigDict(extra="forbid")

    password: SecretStr = Field(
        min_length=UserSettings.MIN_PASSWORD_LENGTH,
        max_length=UserSettings.MAX_PASSWORD_LENGTH,
        json_schema_extra=add_password_pattern_to_string_schema,
        description="New password",
    )

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: SecretStr) -> SecretStr:
        """Validate password using domain entity validation."""
        from filomesa.domain.entities.user import User

        try:
            User.validate_password_strength(v.get_secret_value())
            return v
        except ValueError as e:
            raise ValueError(str(e)) from e


class ApiKeyUpdate(BaseModel):
    """Explicit update intent for a secret API key field."""

    model_config = ConfigDict(extra="forbid")

    mode: ApiKeyUpdateMode
    value: SecretStr | None = None

    @model_validator(mode="after")
    def _validate_value_matches_mode(self) -> Self:
        if self.mode == ApiKeyUpdateMode.SET and self.value is None:
            raise ValueError("value is required when mode is 'set'")
        if self.mode != ApiKeyUpdateMode.SET and self.value is not None:
            raise ValueError("value must not be provided unless mode is 'set'")
        return self


class UpdateLlmProviderSettingsRequest(BaseModel):
    """Request schema for updating LLM provider settings."""

    model_config = ConfigDict(extra="forbid")

    provider_type: str = Field(description="Provider type")
    base_url: str = Field(description="Provider base URL")
    api_key: ApiKeyUpdate = Field(description="API key update intent")
    timeout_seconds: DurationSeconds = Field(description="Request timeout in seconds")
    model_management_url: str = Field(description="Model management URL")


UpdateMediaSettingsRequest = MediaSettings
"""Request schema for updating media settings (media settings are the full request body)."""


class UpdateExportLimitSettingsRequest(BaseModel):
    """Full replacement request for database-owned chat export and import limits."""

    model_config = ConfigDict(extra="forbid")

    zip_max_sessions: int = Field(gt=0)
    zip_max_media_total_bytes: ByteSize = Field(gt=0)
    zip_import_max_archive_bytes: ByteSize = Field(gt=0)
    zip_import_max_uncompressed_bytes: ByteSize = Field(gt=0)
    zip_import_max_members: int = Field(gt=0)
    export_job_retention_seconds: DurationSeconds = Field(gt=0)
    export_job_max_archive_bytes: ByteSize = Field(gt=0)


"""Request schema for updating chat export and import limits."""

UpdateMediaCleanupPolicyRequest = SystemMediaCleanupPolicy
"""Request schema for updating the administrator media cleanup policy."""

UpdateModelSelectorSettingsRequest = ModelSelectorSettings
"""Request schema for updating model selector settings (model selector settings are the full request body)."""

UpdateLlmCatalogSettingsRequest = LiteLLMCatalogSettings
"""Request schema for updating LiteLLM catalog settings (LiteLLM catalog settings are the full request body)."""

UpdateMaintenanceSettingsRequest = MaintenanceExecutionSettings
UpdateChatStreamingSettingsRequest = ChatStreamingSettings


class AdminMediaAssetOperationRequest(BaseModel):
    """Request schema for selected admin asset operations."""

    model_config = ConfigDict(extra="forbid")

    dry_run: bool = False
    reason: str | None = Field(default=None, max_length=1000)
    batch_limit: int = Field(default=MAX_ADMIN_MEDIA_OPERATION_ITEMS, ge=1, le=MAX_ADMIN_MEDIA_OPERATION_ITEMS)
    media_asset_ids: tuple[MediaAssetId, ...] = Field(min_length=1, max_length=MAX_ADMIN_MEDIA_OPERATION_ITEMS)

    @model_validator(mode="after")
    def _validate_selection_within_batch_limit(self) -> Self:
        if len(self.media_asset_ids) > self.batch_limit:
            raise ValueError("media_asset_ids must not exceed batch_limit")
        return self


class AdminMediaDeleteOrphansRequest(BaseModel):
    """Request schema for selected admin orphaned storage operations."""

    model_config = ConfigDict(extra="forbid")

    dry_run: bool = False
    reason: str | None = Field(default=None, max_length=1000)
    batch_limit: int = Field(default=MAX_ADMIN_MEDIA_OPERATION_ITEMS, ge=1, le=MAX_ADMIN_MEDIA_OPERATION_ITEMS)
    orphan_candidate_ids: tuple[OrphanCandidateId, ...] = Field(
        min_length=1, max_length=MAX_ADMIN_MEDIA_OPERATION_ITEMS
    )
    older_than_seconds: DurationSeconds = Field(default=DEFAULT_ORPHAN_GRACE_SECONDS, ge=1)
    cursor: str | None = None
    scan_max_pages: int = Field(default=DEFAULT_ORPHAN_SCAN_MAX_PAGES, ge=1, le=100)

    @model_validator(mode="after")
    def _validate_selection_within_batch_limit(self) -> Self:
        if len(self.orphan_candidate_ids) > self.batch_limit:
            raise ValueError("orphan_candidate_ids must not exceed batch_limit")
        return self


class AdminMediaCreateScanRunRequest(BaseModel):
    """Request schema for starting an admin media scan run."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=1000)
    limit: int = Field(default=DEFAULT_ADMIN_MEDIA_LIST_LIMIT, ge=1, le=100)
    include_storage_orphans: bool = True
    include_missing_storage: bool = True
    include_pending_objects: bool = False

"""Admin response schemas."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from filomesa.domain.constants import ExportSettingsDefaults, MediaSettingsDefaults, SecuritySettings
from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds, UserId
from filomesa.domain.value_objects.media_cleanup_policy import (
    DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY,
    SystemMediaCleanupPolicy,
)
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.system_config import (
    ClientImageResizePolicy,
    CookieSameSite,
    LiteLLMCatalogSettings,
)
from filomesa.infrastructure.database.models import UserRole
from filomesa.presentation.schemas.responses.maintenance import (
    MaintenanceSettingsResponse,
)


class LiteLLMCatalogRefreshResponse(BaseModel):
    """Result of an administrator-triggered catalog refresh."""

    refreshed: bool
    model_count: int = Field(ge=0)


class LiteLLMCatalogStatusResponse(BaseModel):
    """Status of the persisted LiteLLM catalog cache."""

    fetched_at: datetime | None
    fetch_url: str | None
    model_count: int = Field(ge=0)


class AdminUserResponse(BaseModel):
    """Response schema for user information."""

    id: UserId | None
    username: str
    email: EmailStr | None
    role: UserRole
    is_active: bool
    created_at: datetime | None
    expires_at: datetime | None


class UserListResponse(BaseModel):
    """Response schema for user list item."""

    id: UserId | None
    username: str
    email: EmailStr | None
    role: UserRole
    is_active: bool


class UsersResponse(BaseModel):
    """Response schema for paginated user list."""

    users: list[AdminUserResponse]
    total: int
    page: int
    limit: int
    total_pages: int


class CorsSettingsResponse(BaseModel):
    """Response schema for CORS settings."""

    origins: list[str]
    credentials: bool
    methods: list[str]
    headers: list[str]


class LoggingSettingsResponse(BaseModel):
    """Response schema for logging settings."""

    level: str
    format: str


class LLMProviderSettingsResponse(BaseModel):
    """Response schema for LLM provider settings."""

    provider_type: str
    base_url: str
    api_key: str | None
    timeout_seconds: DurationSeconds
    model_management_url: str
    stream_first_token_timeout_seconds: DurationSeconds
    stream_inter_chunk_timeout_seconds: DurationSeconds


class ChatStreamingSettingsResponse(BaseModel):
    """Response schema for database-owned chat streaming settings."""

    abort_persist_timeout_seconds: DurationSeconds


class DatabaseSettingsResponse(BaseModel):
    """Response schema for database settings."""

    drivername: str
    host: str | None
    port: int | None
    database: str | None


class DefaultsRequiredResponse(BaseModel):
    """Response base whose defaulted fields are required in the generated output schema.

    The server always sends every field, so generated TypeScript types must not make them optional (which forces each
    consumer to invent its own fallback). The Python defaults stay in the generated zod schemas as `.default(...)`.
    """

    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class LiteLLMCatalogSettingsResponse(LiteLLMCatalogSettings, DefaultsRequiredResponse):
    """LiteLLM catalog settings as returned to administrators.

    Subclassing keeps the shared domain type, which is also the update request body, out of the generated
    input/output schema split while making the always-sent fields required for consumers.
    """


class ModelSelectorSettingsResponse(ModelSelectorSettings, DefaultsRequiredResponse):
    """Model selector settings as returned to administrators (see `LiteLLMCatalogSettingsResponse`)."""


class AuthSettingsResponse(DefaultsRequiredResponse):
    """Response schema for authentication settings."""

    # The default is the shipped value; generated schemas expose it so the admin UI can flag a non-default lifetime.
    access_session_expire_seconds: DurationSeconds = Field(default=SecuritySettings.ACCESS_SESSION_EXPIRE_SECONDS)
    refresh_token_expire_seconds: DurationSeconds
    cookie_secure: bool
    cookie_same_site: CookieSameSite
    cookie_domain: str | None


class SecuritySettingsResponse(BaseModel):
    """Response schema for security header settings."""

    x_content_type_options: str
    referrer_policy: str
    content_security_policy: str


class SettingApplyState(StrEnum):
    """Runtime application state for persisted settings."""

    APPLIED = "applied"
    PENDING_RESTART = "pending_restart"


class MediaSettingsResponse(DefaultsRequiredResponse):
    client_image_resize_policy: ClientImageResizePolicy = ClientImageResizePolicy.USER_CONFIGURABLE
    active_client_image_resize_policy: ClientImageResizePolicy = ClientImageResizePolicy.USER_CONFIGURABLE
    client_image_resize_apply_state: SettingApplyState = SettingApplyState.APPLIED
    client_image_resize_max_side_px: int = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX
    active_client_image_resize_max_side_px: int = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX
    client_image_resize_max_bytes: ByteSize = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES
    active_client_image_resize_max_bytes: ByteSize = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES
    client_image_resize_avif_quality_ratio: float = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO
    active_client_image_resize_avif_quality_ratio: float = MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO
    client_image_resize_strategy_apply_state: SettingApplyState = SettingApplyState.APPLIED
    small_image_quality_threshold_bytes: ByteSize = MediaSettingsDefaults.SMALL_IMAGE_QUALITY_THRESHOLD_BYTES
    active_small_image_quality_threshold_bytes: ByteSize = MediaSettingsDefaults.SMALL_IMAGE_QUALITY_THRESHOLD_BYTES
    small_image_quality: int = MediaSettingsDefaults.SMALL_IMAGE_QUALITY
    active_small_image_quality: int = MediaSettingsDefaults.SMALL_IMAGE_QUALITY
    small_image_quality_apply_state: SettingApplyState = SettingApplyState.APPLIED
    message_text_max_bytes: ByteSize = MediaSettingsDefaults.MESSAGE_TEXT_MAX_BYTES
    active_message_text_max_bytes: ByteSize = MediaSettingsDefaults.MESSAGE_TEXT_MAX_BYTES
    message_text_apply_state: SettingApplyState = SettingApplyState.APPLIED


class ExportLimitSettingsResponse(DefaultsRequiredResponse):
    """Response schema for database-owned chat export and import limits."""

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
    export_job_retention_seconds: DurationSeconds = Field(
        default=ExportSettingsDefaults.EXPORT_JOB_RETENTION_SECONDS,
        gt=0,
    )
    export_job_max_archive_bytes: ByteSize = Field(
        default=ExportSettingsDefaults.EXPORT_JOB_MAX_ARCHIVE_BYTES,
        gt=0,
    )


class SystemSettingsResponse(DefaultsRequiredResponse):
    """Response schema for system settings."""

    cors: CorsSettingsResponse
    logging: LoggingSettingsResponse
    llm_provider: LLMProviderSettingsResponse
    chat_streaming: ChatStreamingSettingsResponse
    database: DatabaseSettingsResponse
    auth: AuthSettingsResponse
    security: SecuritySettingsResponse
    media: MediaSettingsResponse = Field(default_factory=MediaSettingsResponse)
    export: ExportLimitSettingsResponse = Field(default_factory=ExportLimitSettingsResponse)
    # A plain default (not a factory) so the generated schemas carry the shipped value for the admin UI.
    media_cleanup_policy: SystemMediaCleanupPolicy = Field(default=DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY)
    model_selector: ModelSelectorSettingsResponse = Field(default_factory=ModelSelectorSettingsResponse)
    llm_catalog: LiteLLMCatalogSettingsResponse = Field(default_factory=LiteLLMCatalogSettingsResponse)
    maintenance: MaintenanceSettingsResponse

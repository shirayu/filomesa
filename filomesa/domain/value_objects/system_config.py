"""System configuration value object."""

from enum import StrEnum
from typing import Self
from urllib.parse import urlsplit

from pydantic import (
    AnyUrl,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    TypeAdapter,
    ValidationError,
    field_validator,
    model_validator,
)

from filomesa.domain.constants import (
    ExportSettingsDefaults,
    MediaSettingsDefaults,
    SecuritySettings,
    SystemConfigDefaults,
)
from filomesa.domain.value_objects.identifiers import ByteSize, DurationSeconds
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.media_cleanup_policy import (
    DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY,
    SystemMediaCleanupPolicy,
)
from filomesa.domain.value_objects.media_quality_constraints import IMAGE_QUALITY_MAX, IMAGE_QUALITY_MIN
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.provider_url import ProviderUrlViolation, find_provider_url_violation


def find_litellm_catalog_fetch_url_violation(value: str) -> ProviderUrlViolation | None:
    """Return provider URL safety violations for a catalog URL write."""
    return find_provider_url_violation(value)


def _is_valid_origin_host(host: str) -> bool:
    """Check DNS label syntax after Pydantic has parsed and canonicalized the URL."""
    if host.startswith("[") and host.endswith("]"):
        return True
    labels = host.rstrip(".").split(".")
    return len(host) <= 253 and all(
        label
        and len(label) <= 63
        and label[0].isalnum()
        and label[-1].isalnum()
        and all(character.isalnum() or character == "-" for character in label)
        for label in labels
    )


class CorsSettings(BaseModel):
    """CORS settings."""

    model_config = ConfigDict(extra="forbid")

    origins: list[str] = Field(default_factory=list)
    credentials: bool = SystemConfigDefaults.CORS_CREDENTIALS
    methods: list[str] = Field(default_factory=lambda: ["*"])
    headers: list[str] = Field(default_factory=lambda: ["*"])

    @model_validator(mode="after")
    def validate_wildcard_credentials(self) -> Self:
        """Reject wildcard origins when credentialed CORS is enabled."""
        if self.credentials and "*" in self.origins:
            raise ValueError("CORS wildcard origin is not allowed when credentials are enabled")
        return self


class HttpsOrigin(BaseModel):
    """A canonical HTTPS origin accepted by the database operator CLI."""

    model_config = ConfigDict(extra="forbid")

    value: str

    @field_validator("value")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        """Require an HTTPS origin without URL components beyond authority."""
        if not value or value != value.strip() or "?" in value or "#" in value:
            raise ValueError("origin must be an absolute HTTPS origin")
        try:
            raw_url = urlsplit(value)
            parsed = TypeAdapter(AnyUrl).validate_python(value)
            normalized_url = urlsplit(str(parsed))
        except (ValueError, ValidationError) as exc:
            raise ValueError("origin must be an absolute HTTPS origin") from exc
        if (
            raw_url.path
            or parsed.scheme != "https"
            or not parsed.host
            or not _is_valid_origin_host(parsed.host)
            or parsed.username is not None
            or parsed.password is not None
            or "*" in parsed.host
        ):
            raise ValueError("origin must be an absolute HTTPS origin")
        return f"https://{normalized_url.netloc}"


class SecurityHeaderSettings(BaseModel):
    """Security header settings."""

    model_config = ConfigDict(extra="forbid")

    x_content_type_options: str = SystemConfigDefaults.SECURITY_X_CONTENT_TYPE_OPTIONS
    referrer_policy: str = SystemConfigDefaults.SECURITY_REFERRER_POLICY
    content_security_policy: str = SystemConfigDefaults.SECURITY_CONTENT_SECURITY_POLICY


class ApiKeyUpdateMode(StrEnum):
    """Update intent for a secret API key field."""

    KEEP = "keep"
    SET = "set"
    CLEAR = "clear"


class LLMProviderSettings(BaseModel):
    """LLM provider settings."""

    model_config = ConfigDict(extra="forbid")

    provider_type: str = SystemConfigDefaults.LLM_PROVIDER_TYPE
    base_url: str = SystemConfigDefaults.LLM_PROVIDER_BASE_URL
    api_key: SecretStr | None = None
    timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_TIMEOUT
    model_management_url: str = SystemConfigDefaults.LLM_PROVIDER_MODEL_MANAGEMENT_URL
    stream_first_token_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_FIRST_TOKEN_TIMEOUT
    stream_inter_chunk_timeout_seconds: DurationSeconds = SystemConfigDefaults.LLM_PROVIDER_STREAM_INTER_CHUNK_TIMEOUT


class ChatStreamingSettings(BaseModel):
    """Database-owned chat streaming settings."""

    model_config = ConfigDict(extra="forbid")

    abort_persist_timeout_seconds: DurationSeconds = Field(
        default=SystemConfigDefaults.CHAT_STREAMING_ABORT_PERSIST_TIMEOUT,
        gt=0,
        description="Timeout seconds for cancellation-time partial assistant persistence",
    )


class LiteLLMCatalogSettings(BaseModel):
    """LiteLLM input-limit catalog fetch settings."""

    model_config = ConfigDict(extra="forbid")

    fetch_url: str = SystemConfigDefaults.LITELLM_CATALOG_FETCH_URL
    ttl_seconds: DurationSeconds = SystemConfigDefaults.LITELLM_CATALOG_TTL_SECONDS

    @field_validator("fetch_url")
    @classmethod
    def validate_fetch_url(cls, value: str) -> str:
        """Require the catalog source to be an absolute HTTPS URL."""
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("fetch_url must be an absolute HTTPS URL")
        return value


class LoggingSettings(BaseModel):
    """Logging settings."""

    model_config = ConfigDict(extra="forbid")

    level: str = SystemConfigDefaults.LOGGING_LEVEL
    format: str = SystemConfigDefaults.LOGGING_FORMAT


class CookieSameSite(StrEnum):
    """Cookie SameSite policy values."""

    LAX = "lax"
    STRICT = "strict"
    NONE = "none"


class ClientImageResizePolicy(StrEnum):
    REQUIRED = "required"
    USER_CONFIGURABLE = "user_configurable"
    DISABLED = "disabled"


class MediaSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_image_resize_policy: ClientImageResizePolicy = ClientImageResizePolicy.USER_CONFIGURABLE
    client_image_resize_max_side_px: int = Field(
        default=MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_SIDE_PX,
        ge=1,
    )
    client_image_resize_max_bytes: ByteSize = Field(default=MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_MAX_BYTES)
    client_image_resize_avif_quality_ratio: float = Field(
        default=MediaSettingsDefaults.CLIENT_IMAGE_RESIZE_AVIF_QUALITY_RATIO,
        ge=0,
        le=1,
    )
    small_image_quality_threshold_bytes: ByteSize = Field(
        default=MediaSettingsDefaults.SMALL_IMAGE_QUALITY_THRESHOLD_BYTES
    )
    small_image_quality: int = Field(
        default=MediaSettingsDefaults.SMALL_IMAGE_QUALITY,
        ge=IMAGE_QUALITY_MIN,
        le=IMAGE_QUALITY_MAX,
    )
    message_text_max_bytes: ByteSize = Field(
        default=MediaSettingsDefaults.MESSAGE_TEXT_MAX_BYTES,
        description="Combined UTF-8 byte limit for message text and inline text attachments.",
    )


class ExportLimitSettings(BaseModel):
    """Database-owned chat export and import size limits."""

    model_config = ConfigDict(extra="forbid")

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


class AuthSettings(BaseModel):
    """Authentication settings."""

    model_config = ConfigDict(extra="forbid")

    access_session_expire_seconds: DurationSeconds = Field(
        default=SecuritySettings.ACCESS_SESSION_EXPIRE_SECONDS, frozen=True
    )


class SystemConfig(BaseModel):
    """System configuration value object."""

    model_config = ConfigDict(extra="forbid")

    cors: CorsSettings = Field(default_factory=CorsSettings)
    security_headers: SecurityHeaderSettings = Field(default_factory=SecurityHeaderSettings)
    llm_provider: LLMProviderSettings = Field(default_factory=LLMProviderSettings)
    chat_streaming: ChatStreamingSettings = Field(default_factory=ChatStreamingSettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    auth: AuthSettings = Field(default_factory=AuthSettings)
    media: MediaSettings = Field(default_factory=MediaSettings)
    export: ExportLimitSettings = Field(default_factory=ExportLimitSettings)
    media_cleanup_policy: SystemMediaCleanupPolicy = Field(default_factory=lambda: DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY)
    model_selector: ModelSelectorSettings = Field(default_factory=ModelSelectorSettings)
    llm_catalog: LiteLLMCatalogSettings = Field(default_factory=LiteLLMCatalogSettings)

    maintenance: MaintenanceExecutionSettings = Field(default_factory=MaintenanceExecutionSettings)

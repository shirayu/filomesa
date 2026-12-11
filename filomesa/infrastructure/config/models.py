from pathlib import Path
from typing import Self

from pydantic import AnyHttpUrl, BaseModel, Field, SecretStr, model_validator

from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.system_config import CookieSameSite, ExportLimitSettings, MediaSettings
from filomesa.infrastructure.config.environment_models import Environment
from filomesa.infrastructure.config.maintenance import MaintenanceSettings
from filomesa.infrastructure.config.runtime_write import RuntimeWriteEpochToken


class ApiSettings(BaseModel):
    """API server settings."""

    host: str = Field(description="API server host")
    port: int = Field(description="API server port")


class CorsSettings(BaseModel):
    """CORS settings."""

    origins: list[str] = Field(
        description="Additional CORS origins (server port origins are added automatically)",
    )
    credentials: bool = Field(description="Allow credentials")
    methods: list[str] = Field(description="Allowed methods")
    headers: list[str] = Field(description="Allowed headers")

    @model_validator(mode="after")
    def validate_wildcard_credentials(self) -> Self:
        """Reject wildcard origins when credentialed CORS is enabled."""
        if self.credentials and "*" in self.origins:
            raise ValueError("CORS wildcard origin is not allowed when credentials are enabled")
        return self


class AuthSettings(BaseModel):
    """Authentication and cookie settings."""

    access_session_expire_seconds: DurationSeconds = Field(
        gt=0,
        description="Access session expiration in seconds",
    )
    refresh_token_expire_seconds: DurationSeconds = Field(
        gt=0,
        description="Refresh token expiration in seconds",
    )
    cookie_secure: bool = Field(
        description="Set Secure on auth cookies",
    )
    cookie_same_site: CookieSameSite = Field(
        description="Auth cookie SameSite policy",
    )
    cookie_domain: str | None = Field(
        description="Auth cookie Domain attribute; unset keeps host-only cookies",
    )
    refresh_token_hash_pepper: SecretStr = Field(
        min_length=32,
        description="Server-side pepper used when hashing refresh tokens",
    )
    auth_session_token_hash_pepper: SecretStr = Field(
        min_length=32,
        description="Server-side pepper used when hashing auth session tokens",
    )

    @model_validator(mode="after")
    def validate_cookie_security(self) -> Self:
        """SameSite=None cookies require Secure to avoid browser rejection."""
        if self.cookie_same_site is CookieSameSite.NONE and not self.cookie_secure:
            raise ValueError("SameSite=None requires cookie_secure=True")
        return self

    @model_validator(mode="after")
    def validate_distinct_token_peppers(self) -> Self:
        """Refresh-token and auth-session token hashes must use separate peppers."""
        if self.refresh_token_hash_pepper.get_secret_value() == self.auth_session_token_hash_pepper.get_secret_value():
            raise ValueError("refresh_token_hash_pepper and auth_session_token_hash_pepper must be different")
        return self


class SecurityHeaderSettings(BaseModel):
    """Security header settings."""

    x_content_type_options: str = Field(description="X-Content-Type-Options header value")
    referrer_policy: str = Field(description="Referrer-Policy header value")
    content_security_policy: str = Field(
        description="Content-Security-Policy header value",
    )
    allow_insecure_media_http: bool = Field(
        description="Allow an http: media delivery origin in CSP img-src for self-hosted media storage",
    )
    media_delivery_origin: str | None = Field(
        description="Origin of presigned media URLs allowed in CSP img-src, derived from storage settings",
    )
    hsts_enabled: bool = Field(
        description="Send Strict-Transport-Security; operator opt-in because browsers remember it per host name",
    )


class LLMProviderSettings(BaseModel):
    """LLM Provider settings."""

    provider_type: str = Field(description="Provider type (openai_compatible, etc.)")
    base_url: str = Field(description="Provider base URL for OpenAI-compatible API")
    api_key: SecretStr | None = Field(description="API key (if required)")
    timeout_seconds: DurationSeconds = Field(description="Request timeout_seconds in seconds")
    model_management_url: str = Field(description="Model management URL")
    stream_first_token_timeout_seconds: DurationSeconds = Field(
        description="Timeout in seconds until first streaming token"
    )
    stream_inter_chunk_timeout_seconds: DurationSeconds = Field(
        description="Timeout in seconds between streaming chunks"
    )


class DatabaseSettings(BaseModel):
    """Database settings."""

    url: str = Field(min_length=1, description="Database URL")


class LoggingSettings(BaseModel):
    """Logging settings."""

    level: str = Field(description="Log level (e.g. DEBUG, INFO)")
    format: str = Field(description="Log format string")


class StorageSettings(BaseModel):
    """S3-compatible object storage settings."""

    bucket: str = Field(
        min_length=1,
        description="S3 bucket name",
    )
    endpoint_url: str | None = Field(
        description="Custom endpoint URL for SeaweedFS/R2",
    )
    access_key_id: SecretStr | None = Field(
        description="S3 access key ID",
    )
    secret_access_key: SecretStr | None = Field(
        description="S3 secret access key",
    )
    region: str = Field(
        description="S3 region",
    )
    presigned_url_expires_seconds: DurationSeconds = Field(
        gt=0,
        description="Expiry for presigned URLs in seconds (default 1h)",
    )


class ChatStreamingSettings(BaseModel):
    """Chat streaming runtime settings."""

    abort_persist_timeout_seconds: DurationSeconds = Field(
        gt=0,
        description="Timeout seconds for cancellation-time partial assistant persistence",
    )


class RuntimeWriteSettings(BaseModel):
    """Protected runtime transaction settings."""

    epoch_token: RuntimeWriteEpochToken


class Settings(BaseModel):
    """Application settings."""

    api: ApiSettings
    media_transform_endpoint: AnyHttpUrl | None
    cors: CorsSettings
    security_headers: SecurityHeaderSettings
    llm_provider: LLMProviderSettings
    logging: LoggingSettings
    database: DatabaseSettings
    auth: AuthSettings
    storage: StorageSettings
    export: ExportLimitSettings
    chat_streaming: ChatStreamingSettings
    runtime_write: RuntimeWriteSettings
    maintenance: MaintenanceSettings
    maintenance_execution: MaintenanceExecutionSettings
    maintenance_execution: MaintenanceExecutionSettings
    media: MediaSettings
    environment: Environment
    error_debug_details_enabled: bool
    workflow_presets_dir: Path

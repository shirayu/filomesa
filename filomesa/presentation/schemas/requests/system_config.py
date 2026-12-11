"""Request schema for the internal system configuration endpoint."""

from pydantic import BaseModel, ConfigDict, Field

from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.media_cleanup_policy import DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.system_config import (
    AuthSettings,
    ChatStreamingSettings,
    CorsSettings,
    ExportLimitSettings,
    LiteLLMCatalogSettings,
    LLMProviderSettings,
    LoggingSettings,
    MediaSettings,
    SecurityHeaderSettings,
    SystemMediaCleanupPolicy,
)


class UpdateSystemConfigInternalRequest(BaseModel):
    """Whole-config request schema for the internal CLI-only settings endpoint.

    Not used by the browser admin UI, which only calls the region-scoped
    `PUT /api/admin/settings/*` endpoints above.
    """

    model_config = ConfigDict(extra="forbid")

    cors: CorsSettings = Field(default_factory=CorsSettings, description="CORS settings")
    security_headers: SecurityHeaderSettings = Field(
        default_factory=SecurityHeaderSettings,
        description="Security header settings",
    )
    llm_provider: LLMProviderSettings = Field(default_factory=LLMProviderSettings, description="LLM provider settings")
    chat_streaming: ChatStreamingSettings = Field(
        default_factory=ChatStreamingSettings,
        description="Database-owned chat streaming settings",
    )
    logging: LoggingSettings = Field(default_factory=LoggingSettings, description="Logging settings")
    auth: AuthSettings = Field(default_factory=AuthSettings, description="Authentication settings")
    media: MediaSettings = Field(default_factory=MediaSettings, description="Media processing settings")
    export: ExportLimitSettings = Field(description="Chat export and import limits")
    media_cleanup_policy: SystemMediaCleanupPolicy = Field(
        default_factory=lambda: DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY,
        description="Administrator media cleanup policy",
    )
    model_selector: ModelSelectorSettings = Field(
        default_factory=ModelSelectorSettings, description="Model selector settings"
    )
    llm_catalog: LiteLLMCatalogSettings = Field(
        default_factory=LiteLLMCatalogSettings,
        description="LiteLLM catalog settings",
    )
    maintenance: MaintenanceExecutionSettings = Field(
        default_factory=MaintenanceExecutionSettings,
        description="Database-owned maintenance execution settings",
    )

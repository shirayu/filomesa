"""Whole-config update use case for CLI and database-recovery callers only.

Not exposed over the browser-facing admin settings HTTP API, which only accepts
the region-scoped commands in sibling modules. Kept for `server-config`/
`db server-config` CLI commands that legitimately need to read-modify-write the
entire configuration.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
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
    SystemConfig,
    SystemMediaCleanupPolicy,
    find_litellm_catalog_fetch_url_violation,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class UpdateSystemConfigInput(BaseModel):
    """Whole-config input payload for CLI and database-recovery callers."""

    model_config = ConfigDict(extra="forbid")

    cors: CorsSettings
    security_headers: SecurityHeaderSettings
    llm_provider: LLMProviderSettings
    chat_streaming: ChatStreamingSettings = Field(default_factory=ChatStreamingSettings)
    logging: LoggingSettings
    auth: AuthSettings
    media: MediaSettings = Field(default_factory=MediaSettings)
    export: ExportLimitSettings
    media_cleanup_policy: SystemMediaCleanupPolicy = Field(default_factory=lambda: DEFAULT_SYSTEM_MEDIA_CLEANUP_POLICY)
    model_selector: ModelSelectorSettings = Field(default_factory=ModelSelectorSettings)
    llm_catalog: LiteLLMCatalogSettings = Field(default_factory=LiteLLMCatalogSettings)
    maintenance: MaintenanceExecutionSettings = Field(default_factory=MaintenanceExecutionSettings)


class UpdateSystemConfigUseCaseRequest(UseCaseRequest):
    """Request payload for whole-config update (CLI/internal use only)."""

    payload: UpdateSystemConfigInput


class UpdateSystemConfigUseCaseResponse(UseCaseResponse):
    """Response payload for whole-config update (CLI/internal use only)."""

    config: SystemConfig


class UpdateSystemConfigUseCase(
    BaseUseCase[UpdateSystemConfigUseCaseRequest, UpdateSystemConfigUseCaseResponse],
):
    """Whole-config update use case for CLI and database-recovery callers only."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        """Initialize use case with unit of work dependency."""
        self._uow = unit_of_work

    async def execute(self, request: UpdateSystemConfigUseCaseRequest) -> UpdateSystemConfigUseCaseResponse:
        """Execute the use case."""
        async with self._uow:
            current_config = await self._uow.system_config.get()
            if current_config is None:
                current_config = SystemConfig()

            violation = find_litellm_catalog_fetch_url_violation(request.payload.llm_catalog.fetch_url)
            if violation is not None:
                raise AppException(ValidationErrorCode.REQUEST_VALIDATION, str(violation))

            try:
                config = SystemConfig.model_validate(request.payload.model_dump())
            except ValidationError as exc:  # pragma: no cover - validation handled uniformly
                raise AppException(
                    ValidationErrorCode.REQUEST_VALIDATION, "invalid system configuration payload"
                ) from exc

            if config.llm_provider.api_key is None and current_config.llm_provider.api_key is not None:
                config = config.model_copy(
                    update={
                        "llm_provider": config.llm_provider.model_copy(
                            update={"api_key": current_config.llm_provider.api_key}
                        )
                    }
                )

            try:
                updated_config = await self._uow.system_config.upsert(config)
            except Exception as exc:  # noqa: BLE001 - repository errors mapped to AppException
                raise AppException(ServerErrorCode.INTERNAL_ERROR, "failed to persist system configuration") from exc

            await self._uow.commit()

            return UpdateSystemConfigUseCaseResponse(config=updated_config)

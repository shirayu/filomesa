"""SystemConfig use case tests."""

from __future__ import annotations

import pytest
from pydantic import SecretStr, ValidationError

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    SystemMediaCleanupPolicy,
)
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.system_config import (
    ApiKeyUpdateMode,
    AuthSettings,
    CorsSettings,
    ExportLimitSettings,
    LiteLLMCatalogSettings,
    LLMProviderSettings,
    LoggingSettings,
    MediaSettings,
    SecurityHeaderSettings,
    SystemConfig,
)
from filomesa.usecase.system_config import (
    GetSystemConfigUseCase,
    GetSystemConfigUseCaseRequest,
    LlmProviderApiKeyUpdate,
    UpdateExportLimitSettingsUseCase,
    UpdateExportLimitSettingsUseCaseRequest,
    UpdateLlmProviderSettingsUseCase,
    UpdateLlmProviderSettingsUseCaseRequest,
    UpdateMediaCleanupPolicyUseCase,
    UpdateMediaCleanupPolicyUseCaseRequest,
    UpdateMediaSettingsUseCase,
    UpdateMediaSettingsUseCaseRequest,
    UpdateModelSelectorSettingsUseCase,
    UpdateModelSelectorSettingsUseCaseRequest,
    UpdateSystemConfigInput,
    UpdateSystemConfigUseCase,
    UpdateSystemConfigUseCaseRequest,
)
from tests.unit.stubs.system_config_repositories import StubSystemConfigRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _sample_payload(
    *,
    cors: CorsSettings | None = None,
    security_headers: SecurityHeaderSettings | None = None,
    llm_provider: LLMProviderSettings | None = None,
    logging: LoggingSettings | None = None,
    auth: AuthSettings | None = None,
) -> UpdateSystemConfigInput:
    """Create a reusable payload with optional typed overrides."""
    return UpdateSystemConfigInput(
        cors=cors or CorsSettings(origins=["http://localhost:5173"], credentials=True),
        security_headers=security_headers
        or SecurityHeaderSettings(
            x_content_type_options="nosniff",
            referrer_policy="no-referrer",
            content_security_policy="default-src 'self'",
        ),
        llm_provider=llm_provider
        or LLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://llm:8000/v1",
            api_key=SecretStr("api-key"),
            timeout_seconds=60,
            model_management_url="http://llm:8000",
        ),
        logging=logging or LoggingSettings(level="INFO", format="json"),
        auth=auth or AuthSettings(),
        export=ExportLimitSettings(),
    )


def test_cors_settings_rejects_wildcard_with_credentials() -> None:
    """Domain CORS settings should reject wildcard origins with credentials."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="wildcard origin"):
        CorsSettings(origins=["*"], credentials=True)


def test_update_system_config_input_rejects_non_mapping_input() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        UpdateSystemConfigInput.model_validate("legacy-system-config")


def test_system_config_rejects_null_export_region() -> None:
    with pytest.raises(ValidationError):
        SystemConfig.model_validate({"export": None})


class ControlledSystemConfigRepository(StubSystemConfigRepository):
    """Stub repository that can raise controlled errors for get/upsert."""

    def __init__(
        self,
        *,
        existing: SystemConfig | None = None,
        get_error: Exception | None = None,
        upsert_error: Exception | None = None,
    ) -> None:
        super().__init__()
        self._config = existing
        self._get_error = get_error
        self._upsert_error = upsert_error

    async def get(self) -> SystemConfig | None:
        if self._get_error is not None:
            raise self._get_error
        return await super().get()

    async def upsert(self, config: SystemConfig) -> SystemConfig:
        if self._upsert_error is not None:
            raise self._upsert_error
        return await super().upsert(config)


@pytest.mark.asyncio
async def test_get_system_config_returns_default_when_missing() -> None:
    """Ensure GetSystemConfigUseCase returns default config when nothing stored."""
    uow = StubUnitOfWork()
    use_case = GetSystemConfigUseCase(uow)

    response = await use_case.execute(GetSystemConfigUseCaseRequest())

    assert isinstance(response.config, SystemConfig)
    assert uow._committed is True


@pytest.mark.asyncio
async def test_get_system_config_returns_existing_config() -> None:
    """System config retrieval should return stored configuration."""
    uow = StubUnitOfWork()
    existing = SystemConfig(cors=CorsSettings(origins=["http://example.test:9000"], credentials=False))
    uow._system_config._config = existing
    use_case = GetSystemConfigUseCase(uow)

    response = await use_case.execute(GetSystemConfigUseCaseRequest())

    assert response.config.cors.origins == ["http://example.test:9000"]


@pytest.mark.asyncio
async def test_get_system_config_can_require_persisted_config() -> None:
    """Runtime startup cannot fall back to a default SystemConfig."""
    uow = StubUnitOfWork()
    use_case = GetSystemConfigUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(GetSystemConfigUseCaseRequest(require_existing=True))

    assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR
    assert uow._committed is False


@pytest.mark.asyncio
async def test_get_system_config_converts_repository_errors_to_app_exception() -> None:
    """Repository failures should surface as AppException with INTERNAL_ERROR code."""
    uow = StubUnitOfWork()
    failing_repo = ControlledSystemConfigRepository(get_error=RuntimeError("db failure"))
    uow._system_config = failing_repo
    use_case = GetSystemConfigUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(GetSystemConfigUseCaseRequest())

    exception = exc_info.value
    assert exception.error_code == ServerErrorCode.INTERNAL_ERROR
    assert uow._committed is False


@pytest.mark.asyncio
async def test_update_system_config_upserts_configuration() -> None:
    """UpdateSystemConfigUseCase should persist payload and commit."""
    uow = StubUnitOfWork()
    use_case = UpdateSystemConfigUseCase(uow)
    payload = _sample_payload()

    response = await use_case.execute(UpdateSystemConfigUseCaseRequest(payload=payload))

    assert response.config.logging.level == "INFO"
    assert uow._system_config._config is not None
    assert uow._committed is True


@pytest.mark.asyncio
async def test_update_system_config_preserves_existing_llm_api_key() -> None:
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        llm_provider=LLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://stored:8000/v1",
            api_key=SecretStr("stored-api-key"),
            timeout_seconds=30,
            model_management_url="http://stored:8000",
        )
    )
    use_case = UpdateSystemConfigUseCase(uow)
    payload = _sample_payload(
        llm_provider=LLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://llm:8000/v1",
            api_key=None,
            timeout_seconds=60,
            model_management_url="http://llm:8000",
        )
    )

    response = await use_case.execute(UpdateSystemConfigUseCaseRequest(payload=payload))

    assert response.config.llm_provider.api_key is not None
    assert response.config.llm_provider.api_key.get_secret_value() == "stored-api-key"


@pytest.mark.asyncio
async def test_update_system_config_rejects_metadata_catalog_url() -> None:
    from filomesa.domain.errors.codes import ValidationErrorCode

    uow = StubUnitOfWork()
    use_case = UpdateSystemConfigUseCase(uow)
    payload = _sample_payload().model_copy(
        update={"llm_catalog": LiteLLMCatalogSettings(fetch_url="https://169.254.169.254/latest/meta-data/")}
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(UpdateSystemConfigUseCaseRequest(payload=payload))

    assert exc_info.value.error_code is ValidationErrorCode.REQUEST_VALIDATION
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_update_system_config_converts_upsert_errors_to_app_exception() -> None:
    """Upsert failures should be converted into INTERNAL_ERROR AppException."""
    uow = StubUnitOfWork()
    failing_repo = ControlledSystemConfigRepository(
        existing=SystemConfig(), upsert_error=RuntimeError("persist failure")
    )
    uow._system_config = failing_repo
    use_case = UpdateSystemConfigUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(UpdateSystemConfigUseCaseRequest(payload=_sample_payload()))

    exception = exc_info.value
    assert exception.error_code == ServerErrorCode.INTERNAL_ERROR
    assert uow._committed is False


@pytest.mark.asyncio
async def test_update_llm_provider_settings_keep_mode_preserves_existing_key() -> None:
    """ApiKeyUpdateMode.KEEP should leave the stored API key untouched."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        llm_provider=LLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://stored:8000/v1",
            api_key=SecretStr("stored-api-key"),
            timeout_seconds=30,
            model_management_url="http://stored:8000",
        )
    )
    use_case = UpdateLlmProviderSettingsUseCase(uow)

    response = await use_case.execute(
        UpdateLlmProviderSettingsUseCaseRequest(
            provider_type="openai_compatible",
            base_url="http://llm:8000/v1",
            api_key=LlmProviderApiKeyUpdate(mode=ApiKeyUpdateMode.KEEP),
            timeout_seconds=60,
            model_management_url="http://llm:8000",
        )
    )

    assert response.config.llm_provider.api_key is not None
    assert response.config.llm_provider.api_key.get_secret_value() == "stored-api-key"
    assert response.config.llm_provider.base_url == "http://llm:8000/v1"


@pytest.mark.asyncio
async def test_update_llm_provider_settings_set_mode_replaces_key() -> None:
    """ApiKeyUpdateMode.SET should replace the stored API key."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        llm_provider=LLMProviderSettings(api_key=SecretStr("old-key")),
    )
    use_case = UpdateLlmProviderSettingsUseCase(uow)

    response = await use_case.execute(
        UpdateLlmProviderSettingsUseCaseRequest(
            provider_type="openai_compatible",
            base_url="http://llm:8000/v1",
            api_key=LlmProviderApiKeyUpdate(mode=ApiKeyUpdateMode.SET, value="new-key"),
            timeout_seconds=60,
            model_management_url="http://llm:8000",
        )
    )

    assert response.config.llm_provider.api_key is not None
    assert response.config.llm_provider.api_key.get_secret_value() == "new-key"


@pytest.mark.asyncio
async def test_update_llm_provider_settings_clear_mode_removes_key() -> None:
    """ApiKeyUpdateMode.CLEAR should remove the stored API key."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        llm_provider=LLMProviderSettings(api_key=SecretStr("old-key")),
    )
    use_case = UpdateLlmProviderSettingsUseCase(uow)

    response = await use_case.execute(
        UpdateLlmProviderSettingsUseCaseRequest(
            provider_type="openai_compatible",
            base_url="http://llm:8000/v1",
            api_key=LlmProviderApiKeyUpdate(mode=ApiKeyUpdateMode.CLEAR),
            timeout_seconds=60,
            model_management_url="http://llm:8000",
        )
    )

    assert response.config.llm_provider.api_key is None


@pytest.mark.asyncio
async def test_update_media_settings_preserves_other_regions() -> None:
    """UpdateMediaSettingsUseCase must not touch unrelated regions."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        logging=LoggingSettings(level="DEBUG", format="custom-format"),
    )
    use_case = UpdateMediaSettingsUseCase(uow)

    response = await use_case.execute(UpdateMediaSettingsUseCaseRequest(media=MediaSettings(small_image_quality=42)))

    assert response.config.media.small_image_quality == 42
    assert response.config.logging.level == "DEBUG"
    assert response.config.logging.format == "custom-format"


@pytest.mark.asyncio
async def test_update_export_limits_preserves_other_regions() -> None:
    """Admin export-limit updates must not touch unrelated system settings."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(logging=LoggingSettings(level="DEBUG", format="custom-format"))

    response = await UpdateExportLimitSettingsUseCase(uow).execute(
        UpdateExportLimitSettingsUseCaseRequest(export=ExportLimitSettings(zip_max_sessions=91))
    )

    assert response.config.export.zip_max_sessions == 91
    assert response.config.logging.level == "DEBUG"
    assert response.config.logging.format == "custom-format"


@pytest.mark.asyncio
async def test_update_export_limits_replaces_every_field() -> None:
    """Every supplied export limit replaces the stored value as one contract."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        export=ExportLimitSettings(export_job_retention_seconds=259200, export_job_max_archive_bytes=3221225472)
    )
    request_export = ExportLimitSettings(
        zip_max_sessions=42,
        zip_max_media_total_bytes=12,
        zip_import_max_archive_bytes=13,
        zip_import_max_uncompressed_bytes=14,
        zip_import_max_members=15,
        export_job_retention_seconds=16,
        export_job_max_archive_bytes=17,
    )

    response = await UpdateExportLimitSettingsUseCase(uow).execute(
        UpdateExportLimitSettingsUseCaseRequest(export=request_export)
    )

    assert response.config.export == request_export
    assert uow._system_config._config is not None
    assert uow._system_config._config.export == request_export


@pytest.mark.asyncio
async def test_update_media_cleanup_policy_preserves_other_regions() -> None:
    """UpdateMediaCleanupPolicyUseCase must not touch unrelated regions."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        logging=LoggingSettings(level="DEBUG", format="custom-format"),
    )
    use_case = UpdateMediaCleanupPolicyUseCase(uow)

    response = await use_case.execute(
        UpdateMediaCleanupPolicyUseCaseRequest(
            media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
        )
    )

    assert response.config.media_cleanup_policy.mode == MediaCleanupMode.IMMEDIATE
    assert response.config.logging.level == "DEBUG"
    assert response.config.logging.format == "custom-format"


@pytest.mark.asyncio
async def test_update_model_selector_settings_preserves_other_regions() -> None:
    """UpdateModelSelectorSettingsUseCase must not touch unrelated regions."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        logging=LoggingSettings(level="DEBUG", format="custom-format"),
    )
    use_case = UpdateModelSelectorSettingsUseCase(uow)

    response = await use_case.execute(UpdateModelSelectorSettingsUseCaseRequest(model_selector=ModelSelectorSettings()))

    assert response.config.model_selector.context_window_overrides == []
    assert response.config.logging.level == "DEBUG"
    assert response.config.logging.format == "custom-format"

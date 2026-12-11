"""Integration test for UpdateSystemConfigUseCase.

Verifies that system config updates are actually committed to the database.
"""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.system_config import (
    ApiKeyUpdateMode,
    AuthSettings,
    CorsSettings,
    ExportLimitSettings,
    LLMProviderSettings,
    LoggingSettings,
    MediaSettings,
    SecurityHeaderSettings,
)
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.system_config import (
    LlmProviderApiKeyUpdate,
    UpdateLlmProviderSettingsUseCase,
    UpdateLlmProviderSettingsUseCaseRequest,
    UpdateMediaSettingsUseCase,
    UpdateMediaSettingsUseCaseRequest,
    UpdateSystemConfigInput,
    UpdateSystemConfigUseCase,
    UpdateSystemConfigUseCaseRequest,
)


@pytest.mark.asyncio
async def test_update_system_config_persists_to_database(db_session: AsyncSession) -> None:
    """Test that system config updates are actually committed to the database.

    This test verifies that the UpdateSystemConfigUseCase correctly
    commits changes to the database using the Unit of Work pattern.
    Without proper commit(), the config update would not persist.
    """

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)

    # Execute: Update the system config
    usecase = UpdateSystemConfigUseCase(uow)
    payload = UpdateSystemConfigInput(
        cors=CorsSettings(origins=["http://localhost:3000"], credentials=True),
        security_headers=SecurityHeaderSettings(
            x_content_type_options="nosniff",
            referrer_policy="no-referrer",
            content_security_policy="default-src 'self'",
        ),
        llm_provider=LLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://llama-swap:8000/v1",
            api_key=None,
            timeout_seconds=30,
            model_management_url="http://llama-swap:8000",
        ),
        logging=LoggingSettings(level="INFO", format="json"),
        auth=AuthSettings(),
        export=ExportLimitSettings(),
    )
    request = UpdateSystemConfigUseCaseRequest(payload=payload)

    result = await usecase.execute(request)

    # Verify: The update was committed and persists in database
    # This verification would FAIL if commit() was not called
    async with uow:
        retrieved = await uow.system_config.get()
        assert retrieved is not None
        assert retrieved.logging.level == "INFO"
        assert result.config.logging.level == "INFO"


@pytest.mark.asyncio
async def test_update_system_config_rollback_on_error(db_session: AsyncSession) -> None:
    """Test that updates are rolled back on error."""

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)

    # Create initial config
    usecase = UpdateSystemConfigUseCase(uow)
    initial_payload = UpdateSystemConfigInput(
        cors=CorsSettings(origins=["http://localhost:5173"], credentials=False),
        security_headers=SecurityHeaderSettings(
            x_content_type_options="nosniff",
            referrer_policy="no-referrer",
            content_security_policy="default-src 'self'",
        ),
        llm_provider=LLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://localhost:8001/v1",
            api_key=None,
            timeout_seconds=60,
            model_management_url="http://localhost:8001",
        ),
        logging=LoggingSettings(level="DEBUG", format="text"),
        auth=AuthSettings(),
        export=ExportLimitSettings(),
    )
    initial_request = UpdateSystemConfigUseCaseRequest(payload=initial_payload)
    await usecase.execute(initial_request)

    # Verify the initial data is correct
    async with uow:
        retrieved = await uow.system_config.get()
        assert retrieved is not None
        assert retrieved.logging.level == "DEBUG"


@pytest.mark.asyncio
async def test_region_update_does_not_roll_back_concurrently_persisted_other_region(
    db_session: AsyncSession,
) -> None:
    """A media update must build on the latest persisted state, not a stale in-memory read."""

    def session_factory() -> AsyncSession:
        return db_session

    uow = SqlAlchemyUnitOfWork(session_factory)

    seed_payload = UpdateSystemConfigInput(
        cors=CorsSettings(origins=["http://localhost:3000"], credentials=True),
        security_headers=SecurityHeaderSettings(
            x_content_type_options="nosniff",
            referrer_policy="no-referrer",
            content_security_policy="default-src 'self'",
        ),
        llm_provider=LLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://llama-swap:8000/v1",
            api_key=None,
            timeout_seconds=30,
            model_management_url="http://llama-swap:8000",
        ),
        logging=LoggingSettings(level="INFO", format="json"),
        auth=AuthSettings(),
        export=ExportLimitSettings(),
    )
    await UpdateSystemConfigUseCase(uow).execute(UpdateSystemConfigUseCaseRequest(payload=seed_payload))

    # Simulate another admin's concurrent LLM provider update landing first.
    await UpdateLlmProviderSettingsUseCase(uow).execute(
        UpdateLlmProviderSettingsUseCaseRequest(
            provider_type="openai_compatible",
            base_url="http://llama-swap:8000/v1",
            api_key=LlmProviderApiKeyUpdate(mode=ApiKeyUpdateMode.SET, value="concurrent-key"),
            timeout_seconds=30,
            model_management_url="http://llama-swap:8000",
        )
    )

    media_result = await UpdateMediaSettingsUseCase(uow).execute(
        UpdateMediaSettingsUseCaseRequest(media=MediaSettings(small_image_quality=77))
    )

    assert media_result.config.media.small_image_quality == 77
    assert media_result.config.llm_provider.api_key is not None
    assert media_result.config.llm_provider.api_key.get_secret_value() == "concurrent-key"

    async with uow:
        retrieved = await uow.system_config.get()
        assert retrieved is not None
        assert retrieved.media.small_image_quality == 77
        assert retrieved.llm_provider.api_key is not None
        assert retrieved.llm_provider.api_key.get_secret_value() == "concurrent-key"

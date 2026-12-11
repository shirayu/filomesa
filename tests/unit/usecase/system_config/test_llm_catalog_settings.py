"""UpdateLlmCatalogSettingsUseCase tests."""

from __future__ import annotations

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings, LoggingSettings, SystemConfig
from filomesa.usecase.system_config.llm_catalog_settings import (
    UpdateLlmCatalogSettingsUseCase,
    UpdateLlmCatalogSettingsUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_update_persists_the_new_llm_catalog_settings() -> None:
    uow = StubUnitOfWork()
    use_case = UpdateLlmCatalogSettingsUseCase(uow)
    settings = LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json", ttl_seconds=1800)

    response = await use_case.execute(UpdateLlmCatalogSettingsUseCaseRequest(llm_catalog=settings))

    assert response.config.llm_catalog == settings
    stored = await uow.system_config.get()
    assert stored is not None
    assert stored.llm_catalog == settings


@pytest.mark.asyncio
async def test_update_does_not_touch_unrelated_regions() -> None:
    """UpdateLlmCatalogSettingsUseCase must not touch unrelated regions."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        logging=LoggingSettings(level="DEBUG", format="custom-format"),
    )
    use_case = UpdateLlmCatalogSettingsUseCase(uow)
    settings = LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json", ttl_seconds=900)

    response = await use_case.execute(UpdateLlmCatalogSettingsUseCaseRequest(llm_catalog=settings))

    assert response.config.llm_catalog == settings
    assert response.config.logging.level == "DEBUG"
    assert response.config.logging.format == "custom-format"


@pytest.mark.asyncio
async def test_update_rejects_metadata_destination_without_persisting() -> None:
    uow = StubUnitOfWork()
    use_case = UpdateLlmCatalogSettingsUseCase(uow)

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            UpdateLlmCatalogSettingsUseCaseRequest(
                llm_catalog=LiteLLMCatalogSettings(fetch_url="https://169.254.169.254/latest/meta-data/")
            )
        )

    assert exc_info.value.error_code is ValidationErrorCode.FIELD_INVALID
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_update_allows_legacy_saved_metadata_url_to_be_replaced() -> None:
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(
        llm_catalog=LiteLLMCatalogSettings(fetch_url="https://169.254.169.254/legacy")
    )
    use_case = UpdateLlmCatalogSettingsUseCase(uow)

    response = await use_case.execute(
        UpdateLlmCatalogSettingsUseCaseRequest(
            llm_catalog=LiteLLMCatalogSettings(fetch_url="https://example.test/catalog.json")
        )
    )

    assert response.config.llm_catalog.fetch_url == "https://example.test/catalog.json"

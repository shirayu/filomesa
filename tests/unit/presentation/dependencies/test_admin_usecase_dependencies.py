"""Tests for admin use case dependency providers."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogAdmin
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.release_source import ReleaseSource
from filomesa.presentation.dependencies import (
    admin_usecase_dependencies as admin_deps,
)
from tests.factories import make_typed_double
from tests.unit.conftest import make_request


@pytest.mark.asyncio
async def test_admin_usecase_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """Admin dependency providers should construct use cases with UoW."""
    get_uc = MagicMock(return_value=object())
    update_uc = MagicMock(return_value=object())
    media_uc = MagicMock(return_value=object())
    refresh_uc = MagicMock(return_value=object())
    monkeypatch.setattr(admin_deps, "GetSystemConfigUseCase", get_uc)
    monkeypatch.setattr(admin_deps, "UpdateSystemConfigUseCase", update_uc)
    monkeypatch.setattr(admin_deps, "AdminMediaUseCase", media_uc)
    monkeypatch.setattr(admin_deps, "RefreshLlmCatalogUseCase", refresh_uc)

    uow = make_typed_double(UnitOfWorkInterface)
    storage = make_typed_double(MediaStorageInterface)
    catalog = make_typed_double(LiteLLMContextCatalogAdmin)
    request = make_request(object())
    settings = MagicMock()
    settings.maintenance_execution.cleanup_orphaned_media.claim_retry_seconds = 900

    result_get = await admin_deps.get_get_system_config_usecase(request=request, uow=uow)
    result_update = await admin_deps.get_update_system_config_usecase(request=request, uow=uow)
    result_media = await admin_deps.get_admin_media_usecase(
        request=request, storage=storage, uow=uow, settings=settings
    )
    result_refresh = await admin_deps.get_refresh_llm_catalog_usecase(request=request, uow=uow, catalog=catalog)

    get_uc.assert_called_once_with(uow)
    update_uc.assert_called_once_with(uow)
    media_uc.assert_called_once_with(uow=uow, storage=storage, claim_retry_seconds=900)
    refresh_uc.assert_called_once_with(uow, catalog)
    assert result_get is get_uc.return_value
    assert result_update is update_uc.return_value
    assert result_media is media_uc.return_value
    assert result_refresh is refresh_uc.return_value


@pytest.mark.asyncio
async def test_check_release_update_usecase_uses_release_source(monkeypatch: pytest.MonkeyPatch) -> None:
    release_source = make_typed_double(ReleaseSource)
    usecase = object()
    constructor = MagicMock(return_value=usecase)
    monkeypatch.setattr(admin_deps, "CheckReleaseUpdateUseCase", constructor)

    result = await admin_deps.get_check_release_update_usecase(release_source=release_source)

    constructor.assert_called_once_with(release_source)
    assert result is usecase


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("getter_name", "usecase_attr"),
    [
        ("get_update_llm_provider_settings_usecase", "UpdateLlmProviderSettingsUseCase"),
        ("get_update_media_settings_usecase", "UpdateMediaSettingsUseCase"),
        ("get_update_media_cleanup_policy_usecase", "UpdateMediaCleanupPolicyUseCase"),
        ("get_update_model_selector_settings_usecase", "UpdateModelSelectorSettingsUseCase"),
        ("get_update_llm_catalog_settings_usecase", "UpdateLlmCatalogSettingsUseCase"),
        ("get_get_llm_catalog_status_usecase", "GetLlmCatalogStatusUseCase"),
    ],
)
async def test_admin_region_usecase_dependencies(
    monkeypatch: pytest.MonkeyPatch, getter_name: str, usecase_attr: str
) -> None:
    """Region-scoped admin settings dependency providers should construct use cases with UoW."""
    usecase_mock = MagicMock(return_value=object())
    monkeypatch.setattr(admin_deps, usecase_attr, usecase_mock)

    uow = make_typed_double(UnitOfWorkInterface)
    request = make_request(object())

    getter = getattr(admin_deps, getter_name)
    result = await getter(request=request, uow=uow)

    usecase_mock.assert_called_once_with(uow)
    assert result is usecase_mock.return_value

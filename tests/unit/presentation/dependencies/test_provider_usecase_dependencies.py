"""Tests for provider use case dependency providers."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.presentation.dependencies import (
    provider_usecase_dependencies as provider_deps,
)
from tests.factories import make_typed_double
from tests.factories.provider_registry import make_provider_registry
from tests.unit.conftest import make_request


@pytest.mark.asyncio
async def test_provider_usecase_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provider dependency providers should construct use cases with dependencies."""
    import httpx2

    create_uc = MagicMock(return_value=object())
    update_uc = MagicMock(return_value=object())
    delete_uc = MagicMock(return_value=object())
    list_uc = MagicMock(return_value=object())
    status_uc = MagicMock(return_value=object())
    llama_swap_config_uc = MagicMock(return_value=object())
    draft_model_test_uc = MagicMock(return_value=object())
    monkeypatch.setattr(provider_deps, "CreateProviderUseCase", create_uc)
    monkeypatch.setattr(provider_deps, "UpdateProviderUseCase", update_uc)
    monkeypatch.setattr(provider_deps, "DeleteProviderUseCase", delete_uc)
    monkeypatch.setattr(provider_deps, "ListProvidersUseCase", list_uc)
    monkeypatch.setattr(provider_deps, "GetProviderStatusUseCase", status_uc)
    monkeypatch.setattr(provider_deps, "GetLlamaSwapConfigUseCase", llama_swap_config_uc)
    monkeypatch.setattr(provider_deps, "ProviderDraftModelTestUseCase", draft_model_test_uc)

    uow = make_typed_double(UnitOfWorkInterface)
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    provider_registry = make_provider_registry()
    provider_model_list_cache = MagicMock()

    # Mock request with app state
    mock_request = MagicMock()
    mock_request.app.state.provider_registry = provider_registry
    mock_request.app.state.openai_http_client = MagicMock(spec=httpx2.AsyncClient)

    result_create = await provider_deps.get_create_provider_usecase(
        request=mock_request, uow=uow, httpx_client=httpx_client, provider_model_list_cache=provider_model_list_cache
    )
    result_update = await provider_deps.get_update_provider_usecase(
        request=mock_request, uow=uow, httpx_client=httpx_client, provider_model_list_cache=provider_model_list_cache
    )
    result_delete = await provider_deps.get_delete_provider_usecase(
        request=mock_request,
        uow=uow,
        provider_model_list_cache=provider_model_list_cache,
    )
    result_list = await provider_deps.get_list_providers_usecase(uow=uow)
    result_status = await provider_deps.get_provider_status_usecase(request=mock_request)
    result_llama_swap_config = await provider_deps.get_llama_swap_config_usecase(request=mock_request, uow=uow)
    result_draft_model_test = await provider_deps.get_test_provider_draft_model_usecase(
        request=mock_request,
        uow=uow,
        httpx_client=httpx_client,
    )

    # Verify use cases were constructed with expected arguments
    create_uc.assert_called_once()
    update_uc.assert_called_once()
    delete_uc.assert_called_once_with(uow, provider_registry, provider_model_list_cache=provider_model_list_cache)
    list_uc.assert_called_once_with(uow)
    status_uc.assert_called_once_with(provider_registry)
    llama_swap_config_uc.assert_called_once_with(provider_registry, uow)
    draft_model_test_uc.assert_called_once()
    assert result_create is create_uc.return_value
    assert result_update is update_uc.return_value
    assert result_delete is delete_uc.return_value
    assert result_list is list_uc.return_value
    assert result_status is status_uc.return_value
    assert result_llama_swap_config is llama_swap_config_uc.return_value
    assert result_draft_model_test is draft_model_test_uc.return_value


@pytest.mark.asyncio
async def test_provider_usecase_factory_adapters_forward_storage(monkeypatch: pytest.MonkeyPatch) -> None:
    """Create/update provider dependency factories should forward storage from app state."""
    import httpx2

    from filomesa.domain.entities.provider_config import ProviderConfig

    create_uc = MagicMock(return_value=object())
    update_uc = MagicMock(return_value=object())
    draft_uc = MagicMock(return_value=object())
    mock_factory = MagicMock(return_value=object())
    monkeypatch.setattr(provider_deps, "CreateProviderUseCase", create_uc)
    monkeypatch.setattr(provider_deps, "UpdateProviderUseCase", update_uc)
    monkeypatch.setattr(provider_deps, "ProviderDraftModelTestUseCase", draft_uc)
    monkeypatch.setattr(provider_deps, "create_llm_provider_from_config", mock_factory)

    uow = make_typed_double(UnitOfWorkInterface)
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    storage = object()
    request = MagicMock()
    request.app.state.provider_registry = make_provider_registry()
    openai_http_client = MagicMock(spec=httpx2.AsyncClient)
    request.app.state.openai_http_client = openai_http_client
    request.app.state.storage_service = storage
    config = ProviderConfig.model_construct(
        id="provider",
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        timeout_seconds=30,
        model_management_url=None,
        is_active=True,
    )

    await provider_deps.get_create_provider_usecase(request=request, uow=uow, httpx_client=httpx_client)
    create_factory = create_uc.call_args.args[2]
    create_result = create_factory(config, "secret")

    await provider_deps.get_update_provider_usecase(request=request, uow=uow, httpx_client=httpx_client)
    update_factory = update_uc.call_args.args[2]
    update_result = update_factory(config, None)
    await provider_deps.get_test_provider_draft_model_usecase(
        request=request,
        uow=uow,
        httpx_client=httpx_client,
    )
    draft_factory = draft_uc.call_args.args[1]
    draft_result = draft_factory(config, "draft-secret")

    assert create_result is mock_factory.return_value
    assert update_result is mock_factory.return_value
    assert draft_result is mock_factory.return_value
    mock_factory.assert_any_call(
        config,
        api_key="secret",
        httpx_client=httpx_client,
        openai_http_client=openai_http_client,
        storage=storage,
    )
    mock_factory.assert_any_call(
        config,
        api_key=None,
        httpx_client=httpx_client,
        openai_http_client=openai_http_client,
        storage=storage,
    )
    mock_factory.assert_any_call(
        config,
        api_key="draft-secret",
        httpx_client=httpx_client,
        openai_http_client=openai_http_client,
        storage=storage,
    )


def test_provider_registry_missing_raises_configuration_error() -> None:
    """_get_provider_registry should raise when registry is missing."""
    request = make_request(SimpleNamespace())

    with pytest.raises(AppException) as exc_info:
        provider_deps._get_provider_registry(request)

    assert exc_info.value.error_code == ServerErrorCode.CONFIGURATION_ERROR

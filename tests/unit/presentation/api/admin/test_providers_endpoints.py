"""Tests for provider admin endpoints."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from pydantic import SecretStr, ValidationError

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.value_objects.llama_swap_version import evaluate_llama_swap_version
from filomesa.domain.value_objects.provider_draft_model_test import (
    ProviderDraftModelTestErrorCode,
    ProviderDraftModelTestStatus,
)
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.presentation.api import providers as providers_api
from filomesa.presentation.schemas.requests.provider import (
    CreateProviderRequest,
    ProviderDraftModelTestRequest,
    UpdateProviderRequest,
)
from filomesa.presentation.schemas.responses.provider import ProviderDraftModelTestResponse
from filomesa.usecase.provider import (
    CreateProviderUseCase,
    CreateProviderUseCaseRequest,
    CreateProviderUseCaseResponse,
    DeleteProviderUseCase,
    DeleteProviderUseCaseRequest,
    DeleteProviderUseCaseResponse,
    GetLlamaSwapConfigUseCase,
    GetLlamaSwapConfigUseCaseRequest,
    GetLlamaSwapConfigUseCaseResponse,
    GetProviderStatusUseCase,
    GetProviderStatusUseCaseRequest,
    GetProviderStatusUseCaseResponse,
    ListProvidersUseCase,
    ListProvidersUseCaseRequest,
    ListProvidersUseCaseResponse,
    ProviderDraftModelTestUseCase,
    ProviderDraftModelTestUseCaseRequest,
    ProviderDraftModelTestUseCaseResponse,
    UpdateProviderUseCase,
    UpdateProviderUseCaseRequest,
    UpdateProviderUseCaseResponse,
)


def _sample_provider(provider_id: str = "primary") -> ProviderConfig:
    now = datetime.now(UTC)
    return ProviderConfig(
        id=provider_id,
        name="Provider",
        provider_type="openai_compatible",
        base_url="https://example.com",
        timeout_seconds=30,
        model_management_url=None,
        is_active=True,
        created_at=now,
        updated_at=now,
    )


@pytest.mark.asyncio
async def test_list_providers_returns_response() -> None:
    usecase = AsyncMock(spec=ListProvidersUseCase)
    providers = [_sample_provider("alpha"), _sample_provider("beta")]
    usecase.execute.return_value = ListProvidersUseCaseResponse(providers=providers)

    result = await providers_api.list_providers(include_inactive=False, usecase=usecase)

    assert [provider.id for provider in result.providers] == ["alpha", "beta"]
    usecase.execute.assert_awaited_once()
    request_arg = usecase.execute.await_args[0][0]
    assert isinstance(request_arg, ListProvidersUseCaseRequest)
    assert request_arg.include_inactive is False


@pytest.mark.asyncio
async def test_create_provider_passes_request_fields() -> None:
    usecase = AsyncMock(spec=CreateProviderUseCase)
    created = _sample_provider("created")
    usecase.execute.return_value = CreateProviderUseCaseResponse(provider=created)

    request = CreateProviderRequest(
        id="created",
        name="Created",
        provider_type=ProviderType("openai_compatible"),
        base_url="https://example.com",
        api_key=SecretStr("secret"),
        timeout_seconds=45,
        model_management_url="https://example.com/mm",
        is_active=False,
    )

    result = await providers_api.create_provider(request=request, usecase=usecase)

    assert result.id == "created"
    usecase.execute.assert_awaited_once()
    request_arg = usecase.execute.await_args[0][0]
    assert isinstance(request_arg, CreateProviderUseCaseRequest)
    assert request_arg.id == request.id
    assert request_arg.name == request.name
    assert request_arg.api_key == request.api_key


@pytest.mark.asyncio
async def test_update_provider_passes_request_fields() -> None:
    usecase = AsyncMock(spec=UpdateProviderUseCase)
    updated = _sample_provider("updated")
    usecase.execute.return_value = UpdateProviderUseCaseResponse(provider=updated)

    request = UpdateProviderRequest(
        name="Updated",
        base_url="https://updated.example.com",
        api_key=SecretStr("new-key"),
        is_active=True,
    )

    result = await providers_api.update_provider(provider_id="updated", request=request, usecase=usecase)

    assert result.id == "updated"
    usecase.execute.assert_awaited_once()
    request_arg = usecase.execute.await_args[0][0]
    assert isinstance(request_arg, UpdateProviderUseCaseRequest)
    assert request_arg.provider_id == "updated"
    assert request_arg.name == request.name
    assert request_arg.base_url == request.base_url


@pytest.mark.asyncio
async def test_delete_provider_calls_usecase() -> None:
    usecase = AsyncMock(spec=DeleteProviderUseCase)
    usecase.execute.return_value = DeleteProviderUseCaseResponse(success=True)

    result = await providers_api.delete_provider(provider_id="obsolete", usecase=usecase)

    assert result.success is True
    usecase.execute.assert_awaited_once()
    request_arg = usecase.execute.await_args[0][0]
    assert isinstance(request_arg, DeleteProviderUseCaseRequest)
    assert request_arg.provider_id == "obsolete"


@pytest.mark.asyncio
async def test_get_provider_status_unsupported() -> None:
    usecase = AsyncMock(spec=GetProviderStatusUseCase)
    checked_at = datetime.now(UTC)
    usecase.execute.return_value = GetProviderStatusUseCaseResponse(
        provider_id="alpha", supported=False, checked_at=checked_at, performance=None
    )

    result = await providers_api.get_provider_status(provider_id="alpha", usecase=usecase)

    assert result.provider_id == "alpha"
    assert result.supported is False
    assert result.performance is None
    usecase.execute.assert_awaited_once()
    request_arg = usecase.execute.await_args[0][0]
    assert isinstance(request_arg, GetProviderStatusUseCaseRequest)
    assert request_arg.provider_id == "alpha"


@pytest.mark.asyncio
async def test_get_provider_status_supported_with_performance() -> None:
    from filomesa.domain.value_objects.provider_performance import GpuPerformanceStat, ProviderPerformanceStats

    usecase = AsyncMock(spec=GetProviderStatusUseCase)
    checked_at = datetime.now(UTC)
    performance = ProviderPerformanceStats(
        sampled_at=checked_at,
        gpus=[
            GpuPerformanceStat(
                gpu_id="pci:0000:01:00.0", name="RTX 4090", vram_used_size_bytes=1024, vram_total_size_bytes=2048
            )
        ],
    )
    usecase.execute.return_value = GetProviderStatusUseCaseResponse(
        provider_id="llama-swap", supported=True, checked_at=checked_at, performance=performance
    )

    result = await providers_api.get_provider_status(provider_id="llama-swap", usecase=usecase)

    assert result.supported is True
    assert result.performance is not None
    assert result.performance.gpus[0].vram_used_size_bytes == 1024


@pytest.mark.asyncio
async def test_get_llama_swap_config_returns_narrow_readback() -> None:
    from filomesa.domain.value_objects.llama_swap_config import (
        LlamaSwapConfigReadback,
        LlamaSwapConfigValueState,
        LlamaSwapHealthCheckTimeout,
        LlamaSwapReadbackStatus,
        LlamaSwapSendLoadingState,
    )

    usecase = AsyncMock(spec=GetLlamaSwapConfigUseCase)
    config = LlamaSwapConfigReadback(
        status=LlamaSwapReadbackStatus.AVAILABLE,
        version="v253",
        health_check_timeout=LlamaSwapHealthCheckTimeout(
            state=LlamaSwapConfigValueState.EXPLICIT,
            seconds=500,
        ),
        global_send_loading_state=LlamaSwapSendLoadingState(
            state=LlamaSwapConfigValueState.EXPLICIT,
            value=True,
        ),
        models={},
    )
    from filomesa.domain.value_objects.provider_recommendation import (
        LlamaSwapLoadingStateRecommendation,
        LlamaSwapLoadingStateRecommendationStatus,
        LlamaSwapRecommendation,
        LlamaSwapRecommendationNextAction,
        LlamaSwapTimeoutRecommendation,
        LlamaSwapTimeoutRecommendationStatus,
    )

    usecase.execute.return_value = GetLlamaSwapConfigUseCaseResponse(
        config=config,
        recommendation=LlamaSwapRecommendation(
            timeout=LlamaSwapTimeoutRecommendation(
                saved_stream_model_load_timeout_seconds=120,
                recommended_stream_model_load_timeout_seconds=120,
                upstream_health_timeout_seconds=500,
                status=LlamaSwapTimeoutRecommendationStatus.ALIGNED,
                next_action=LlamaSwapRecommendationNextAction.NONE,
            ),
            loading_state=LlamaSwapLoadingStateRecommendation(
                observed_global_send_loading_state=True,
                recommended_global_send_loading_state=True,
                status=LlamaSwapLoadingStateRecommendationStatus.ENABLED,
                next_action=LlamaSwapRecommendationNextAction.NONE,
            ),
        ),
    )

    result = await providers_api.get_llama_swap_config(provider_id="llama", usecase=usecase)

    assert result.status == LlamaSwapReadbackStatus.AVAILABLE
    assert result.version == "v253"
    assert result.health_check_timeout.seconds == 500
    usecase.execute.assert_awaited_once_with(GetLlamaSwapConfigUseCaseRequest(provider_id="llama"))


@pytest.mark.asyncio
async def test_get_llama_swap_config_preserves_existing_recommendation() -> None:
    from filomesa.domain.value_objects.llama_swap_config import (
        LlamaSwapConfigReadback,
        LlamaSwapConfigValueState,
        LlamaSwapHealthCheckTimeout,
        LlamaSwapReadbackStatus,
        LlamaSwapReadbackUnavailableReason,
        LlamaSwapSendLoadingState,
    )
    from filomesa.domain.value_objects.provider_recommendation import (
        LlamaSwapLoadingStateRecommendation,
        LlamaSwapLoadingStateRecommendationStatus,
        LlamaSwapRecommendation,
        LlamaSwapRecommendationNextAction,
        LlamaSwapTimeoutRecommendation,
        LlamaSwapTimeoutRecommendationStatus,
    )

    usecase = AsyncMock(spec=GetLlamaSwapConfigUseCase)
    config = LlamaSwapConfigReadback(
        status=LlamaSwapReadbackStatus.UNAVAILABLE,
        reason=LlamaSwapReadbackUnavailableReason.UNSUPPORTED_VERSION,
        health_check_timeout=LlamaSwapHealthCheckTimeout(state=LlamaSwapConfigValueState.UNAVAILABLE),
        global_send_loading_state=LlamaSwapSendLoadingState(state=LlamaSwapConfigValueState.UNAVAILABLE),
    )
    recommendation = LlamaSwapRecommendation(
        timeout=LlamaSwapTimeoutRecommendation(
            saved_stream_model_load_timeout_seconds=None,
            recommended_stream_model_load_timeout_seconds=120,
            upstream_health_timeout_seconds=None,
            status=LlamaSwapTimeoutRecommendationStatus.UNAVAILABLE,
            next_action=LlamaSwapRecommendationNextAction.INSPECT_PROVIDER_CONFIGURATION,
        ),
        loading_state=LlamaSwapLoadingStateRecommendation(
            observed_global_send_loading_state=None,
            recommended_global_send_loading_state=True,
            status=LlamaSwapLoadingStateRecommendationStatus.UNAVAILABLE,
            next_action=LlamaSwapRecommendationNextAction.INSPECT_UPSTREAM_SNAPSHOT,
        ),
    )
    usecase.execute.return_value = GetLlamaSwapConfigUseCaseResponse(
        config=config,
        recommendation=recommendation,
    )

    result = await providers_api.get_llama_swap_config(provider_id="llama", usecase=usecase)

    assert result.recommendation == recommendation


@pytest.mark.asyncio
async def test_test_provider_draft_model_preserves_omitted_api_key() -> None:
    usecase = AsyncMock(spec=ProviderDraftModelTestUseCase)
    usecase.execute.return_value = ProviderDraftModelTestUseCaseResponse(models=["model-a"], warnings=[])

    result = await providers_api.test_provider_draft_model(
        request=ProviderDraftModelTestRequest(
            provider_type=ProviderType.OPENAI_COMPATIBLE,
            base_url="https://draft.example",
        ),
        usecase=usecase,
    )

    assert [model.id for model in result.root.models] == ["model-a"]
    assert result.model_dump(mode="json") == {
        "models": [{"id": "model-a"}],
        "warnings": [],
        "model_test_status": "success",
        "model_test_error_code": None,
        "llama_swap_compatibility": None,
    }
    request_arg = usecase.execute.await_args.args[0]
    assert isinstance(request_arg, ProviderDraftModelTestUseCaseRequest)
    assert "api_key" not in request_arg.model_fields_set


@pytest.mark.asyncio
async def test_test_provider_draft_model_projects_complete_llama_swap_payload() -> None:
    usecase = AsyncMock(spec=ProviderDraftModelTestUseCase)
    usecase.execute.return_value = ProviderDraftModelTestUseCaseResponse(
        models=[],
        warnings=[],
        model_test_status=ProviderDraftModelTestStatus.ERROR,
        model_test_error_code=ProviderDraftModelTestErrorCode.TIMEOUT,
        llama_swap_compatibility=evaluate_llama_swap_version("v262"),
    )

    result = await providers_api.test_provider_draft_model(
        request=ProviderDraftModelTestRequest(provider_type=ProviderType.LLAMA_SWAP, base_url="https://draft.example"),
        usecase=usecase,
    )

    assert result.model_dump(mode="json") == {
        "models": [],
        "warnings": [],
        "model_test_status": "error",
        "model_test_error_code": "error.provider.draftTestTimeout",
        "llama_swap_compatibility": {
            "actual_version": "v262",
            "eligibility": "unsupported",
            "minimum_supported_version": "v278",
            "reason": "below_minimum",
        },
    }


@pytest.mark.parametrize(
    "error_code",
    [
        "error.provider.draftTestTimeout",
        "error.provider.draftTestUpstreamUnavailable",
        "error.provider.draftTestMalformedResponse",
    ],
)
def test_draft_model_response_accepts_only_closed_error_outcomes(error_code: str) -> None:
    response = ProviderDraftModelTestResponse.model_validate(
        {
            "models": [],
            "warnings": [],
            "model_test_status": "error",
            "model_test_error_code": error_code,
            "llama_swap_compatibility": None,
        }
    )

    assert response.model_dump(mode="json")["model_test_error_code"] == error_code


@pytest.mark.parametrize(
    "payload",
    [
        {
            "models": [],
            "warnings": [],
            "model_test_status": "error",
            "model_test_error_code": "error.provider.notFound",
            "llama_swap_compatibility": None,
        },
        {
            "models": [],
            "warnings": [],
            "model_test_status": "success",
            "model_test_error_code": "error.provider.draftTestTimeout",
            "llama_swap_compatibility": None,
        },
        {
            "models": [],
            "warnings": [],
            "model_test_status": "error",
            "model_test_error_code": None,
            "llama_swap_compatibility": None,
        },
        {
            "models": [{"id": "model-a"}],
            "warnings": [],
            "model_test_status": "error",
            "model_test_error_code": "error.provider.draftTestTimeout",
            "llama_swap_compatibility": None,
        },
        {
            "models": [],
            "warnings": ["model_entry_skipped"],
            "model_test_status": "error",
            "model_test_error_code": "error.provider.draftTestTimeout",
            "llama_swap_compatibility": None,
        },
    ],
)
def test_draft_model_response_rejects_unowned_or_inconsistent_payloads(payload: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProviderDraftModelTestResponse.model_validate(payload)

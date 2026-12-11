"""Tests for safe draft-model discovery through an OpenAI-compatible provider."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from openai import APITimeoutError, AsyncOpenAI

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider


@pytest.fixture
def openai_client() -> AsyncMock:
    client = AsyncMock(spec=AsyncOpenAI)
    client.models = MagicMock()
    client.models.list = AsyncMock()
    client.with_options = MagicMock(spec=AsyncOpenAI.with_options, return_value=client)
    return client


@pytest.fixture
def provider(openai_client: AsyncMock) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(openai_client, storage=None)


@pytest.mark.asyncio
async def test_get_draft_model_test_result_maps_timeout_to_safe_error(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    openai_client.models.list.side_effect = APITimeoutError(
        request=httpx2.Request("GET", "https://example.com/v1/models")
    )

    with pytest.raises(AppException) as exc_info:
        await provider.get_draft_model_test_result()

    assert exc_info.value.error_code is ProviderErrorCode.DRAFT_TEST_TIMEOUT
    assert str(exc_info.value) == "Provider draft model test timed out"


@pytest.mark.asyncio
async def test_get_draft_model_test_result_maps_malformed_response_to_safe_error(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    openai_client.models.list.side_effect = ValueError("invalid model payload")

    with pytest.raises(AppException) as exc_info:
        await provider.get_draft_model_test_result()

    assert exc_info.value.error_code is ProviderErrorCode.DRAFT_TEST_MALFORMED_RESPONSE
    assert str(exc_info.value) == "Provider draft model response was malformed"


@pytest.mark.asyncio
async def test_get_draft_model_test_result_maps_unexpected_failure_to_safe_error(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    openai_client.models.list.side_effect = RuntimeError("upstream unavailable")

    with pytest.raises(AppException) as exc_info:
        await provider.get_draft_model_test_result()

    assert exc_info.value.error_code is ProviderErrorCode.DRAFT_TEST_UPSTREAM_UNAVAILABLE
    assert str(exc_info.value) == "Provider draft model upstream is unavailable"


@pytest.mark.asyncio
async def test_get_draft_model_test_result_returns_only_model_ids(
    provider: OpenAICompatibleProvider,
    openai_client: AsyncMock,
) -> None:
    models_payload = SimpleNamespace(data=[SimpleNamespace(id="model-a"), SimpleNamespace(id="model-b")])
    openai_client.models.list.return_value = models_payload

    result = await provider.get_draft_model_test_result()

    assert result.models == ["model-a", "model-b"]
    assert result.warnings == []


@pytest.mark.asyncio
async def test_llama_swap_adapter_reports_capability_and_version_without_raising() -> None:
    client = MagicMock(spec=httpx2.AsyncClient)
    response = MagicMock(spec=httpx2.Response)
    response.status_code = 200
    response.json.return_value = {"version": "v262"}
    client.get = AsyncMock(return_value=response)
    llama_swap = OpenAICompatibleProvider(
        AsyncMock(spec=AsyncOpenAI),
        storage=None,
        model_management_url="https://models.test",
        httpx_client=client,
        supports_llama_swap_config_readback=True,
    )
    generic = OpenAICompatibleProvider(AsyncMock(spec=AsyncOpenAI), storage=None)

    result = await llama_swap.get_llama_swap_compatibility()

    assert llama_swap.supports_llama_swap_compatibility is True
    assert generic.supports_llama_swap_compatibility is False
    assert result.model_dump(mode="json") == {
        "actual_version": "v262",
        "eligibility": "unsupported",
        "minimum_supported_version": "v278",
        "reason": "below_minimum",
    }

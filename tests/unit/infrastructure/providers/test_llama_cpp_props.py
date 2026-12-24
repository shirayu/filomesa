"""Tests for the direct llama.cpp `/props` capability boundary."""

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest
from openai import AsyncOpenAI
from pydantic import TypeAdapter

from filomesa.domain.value_objects.provider_model import ProviderModel
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.domain.value_objects.reasoning_effort import ReasoningEffort
from filomesa.infrastructure.config.provider_defaults import LLAMA_CPP_PROPS_TIMEOUT_SECONDS
from filomesa.infrastructure.providers.llama_cpp_props import LlamaCppPropsClient, reasoning_efforts_from_props
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from filomesa.usecase.chat.model_capability_signals import extract_provider_capability_signals

_FIXTURES = Path(__file__).parents[3] / "fixtures" / "llama_cpp_props"
_OBJECT_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])
_STRING_LIST_ADAPTER: TypeAdapter[list[str]] = TypeAdapter(list[str])


def _fixture(name: str) -> object:
    return json.loads((_FIXTURES / name).read_text(encoding="utf-8"))


def _model_with_reasoning(model_id: str, efforts: list[str]) -> ProviderModel:
    return ProviderModel.model_validate({"id": model_id, "reasoning": {"supported_efforts": efforts}})


def _model_reasoning(model: ProviderModel) -> dict[str, object]:
    value = getattr(model, "reasoning", None)
    return _OBJECT_ADAPTER.validate_python(value)


def test_props_reads_accepted_levels_from_upstream_shape() -> None:
    assert reasoning_efforts_from_props(_fixture("reasoning_efforts.json")) == ["minimal", "low", "unlisted-level"]


def test_props_removes_rejected_overlap_from_levels() -> None:
    payload: object = {
        "chat_template_caps": {
            "reasoning_effort_levels": ["low", "high"],
            "reasoning_effort_rejected": ["high"],
        }
    }

    assert reasoning_efforts_from_props(payload) == ["low"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        _fixture("no_reasoning_efforts.json"),
        _fixture("malformed_reasoning_efforts.json"),
        _fixture("rejected_reasoning_efforts.json"),
    ],
)
def test_props_missing_or_malformed_declarations_are_unknown(payload: object) -> None:
    assert reasoning_efforts_from_props(payload) is None


def test_props_explicit_empty_levels_remain_an_empty_declaration() -> None:
    payload: object = {"chat_template_caps": {"reasoning_effort_levels": [], "reasoning_effort_rejected": []}}

    assert reasoning_efforts_from_props(payload) == []


def test_props_rejected_levels_leave_an_empty_supported_declaration() -> None:
    assert reasoning_efforts_from_props(_fixture("all_rejected_reasoning_efforts.json")) == []


@pytest.mark.asyncio
async def test_props_request_propagates_cancellation() -> None:
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    httpx_client.get = AsyncMock(side_effect=asyncio.CancelledError)
    client = LlamaCppPropsClient("https://llama.test/props", httpx_client, api_key=None)

    with pytest.raises(asyncio.CancelledError):
        await client.get_reasoning_efforts()


def test_props_unknown_levels_are_dropped_by_shared_capability_normalizer() -> None:
    efforts = reasoning_efforts_from_props(_fixture("unknown_reasoning_efforts.json"))
    model = ProviderModel.model_validate({"id": "model-a", "reasoning": {"supported_efforts": efforts}})

    signals = extract_provider_capability_signals(model)

    assert signals.reasoning_supported is True
    assert signals.reasoning_efforts is None


@pytest.mark.asyncio
async def test_llama_cpp_list_projects_props_once_to_every_model() -> None:
    openai_client = AsyncMock(spec=AsyncOpenAI)
    openai_client.models = MagicMock()
    openai_client.models.list = AsyncMock(
        return_value=SimpleNamespace(
            data=[
                _model_with_reasoning("model-a", ["medium"]),
                ProviderModel(id="model-b"),
            ]
        )
    )
    openai_client.with_options = MagicMock(return_value=openai_client)
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    response = MagicMock(spec=httpx2.Response)
    response.json.return_value = _fixture("reasoning_efforts.json")
    response.raise_for_status.return_value = None
    httpx_client.get = AsyncMock(return_value=response)
    provider = OpenAICompatibleProvider(
        openai_client,
        storage=None,
        llama_cpp_props_url="https://llama.test/props",
        httpx_client=httpx_client,
        api_key="provider-key",
        provider_type=ProviderType.LLAMA_CPP,
    )

    models = await provider.get_available_models()

    assert [model.id for model in models] == ["model-a", "model-b"]
    assert [
        _STRING_LIST_ADAPTER.validate_python(_model_reasoning(model).get("supported_efforts")) for model in models
    ] == [
        ["minimal", "low", "unlisted-level"],
        ["minimal", "low", "unlisted-level"],
    ]
    signals = [extract_provider_capability_signals(model) for model in models]
    assert [(signal.reasoning_supported, signal.reasoning_efforts) for signal in signals] == [
        (True, (ReasoningEffort.NONE, ReasoningEffort.MINIMAL, ReasoningEffort.LOW)),
        (True, (ReasoningEffort.NONE, ReasoningEffort.MINIMAL, ReasoningEffort.LOW)),
    ]
    httpx_client.get.assert_awaited_once_with(
        "https://llama.test/props",
        headers={"Authorization": "Bearer provider-key"},
        timeout=httpx2.Timeout(
            connect=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
            read=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
            write=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
            pool=LLAMA_CPP_PROPS_TIMEOUT_SECONDS,
        ),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [
        httpx2.TimeoutException("timed out"),
        httpx2.HTTPStatusError(
            "failed",
            request=httpx2.Request("GET", "https://llama.test/props"),
            response=httpx2.Response(503),
        ),
    ],
)
async def test_props_failure_keeps_model_listing_and_existing_reasoning(failure: Exception) -> None:
    openai_client = AsyncMock(spec=AsyncOpenAI)
    openai_client.models = MagicMock()
    expected = _model_with_reasoning("model-a", ["medium"])
    openai_client.models.list = AsyncMock(return_value=SimpleNamespace(data=[expected]))
    openai_client.with_options = MagicMock(return_value=openai_client)
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    httpx_client.get = AsyncMock(side_effect=failure)
    provider = OpenAICompatibleProvider(
        openai_client,
        storage=None,
        llama_cpp_props_url="https://llama.test/props",
        httpx_client=httpx_client,
        provider_type=ProviderType.LLAMA_CPP,
    )

    models = await provider.get_available_models()

    assert models == [expected]


@pytest.mark.asyncio
async def test_malformed_props_json_keeps_model_listing_and_existing_reasoning() -> None:
    openai_client = AsyncMock(spec=AsyncOpenAI)
    openai_client.models = MagicMock()
    expected = _model_with_reasoning("model-a", ["medium"])
    openai_client.models.list = AsyncMock(return_value=SimpleNamespace(data=[expected]))
    openai_client.with_options = MagicMock(return_value=openai_client)
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    response = MagicMock(spec=httpx2.Response)
    response.raise_for_status.return_value = None
    response.json.side_effect = ValueError("invalid JSON")
    httpx_client.get = AsyncMock(return_value=response)
    provider = OpenAICompatibleProvider(
        openai_client,
        storage=None,
        llama_cpp_props_url="https://llama.test/props",
        httpx_client=httpx_client,
        provider_type=ProviderType.LLAMA_CPP,
    )

    assert await provider.get_available_models() == [expected]


@pytest.mark.asyncio
async def test_props_request_runs_concurrently_with_model_listing() -> None:
    props_started = asyncio.Event()
    model_started = asyncio.Event()
    openai_client = AsyncMock(spec=AsyncOpenAI)
    openai_client.models = MagicMock()

    async def list_models() -> SimpleNamespace:
        model_started.set()
        await props_started.wait()
        return SimpleNamespace(data=[])

    async def get_props(*_args: object, **_kwargs: object) -> MagicMock:
        props_started.set()
        await model_started.wait()
        response = MagicMock(spec=httpx2.Response)
        response.json.return_value = {"chat_template_caps": {"reasoning_effort_levels": ["low"]}}
        response.raise_for_status.return_value = None
        return response

    openai_client.models.list = AsyncMock(side_effect=list_models)
    openai_client.with_options = MagicMock(return_value=openai_client)
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    httpx_client.get = AsyncMock(side_effect=get_props)
    provider = OpenAICompatibleProvider(
        openai_client,
        storage=None,
        llama_cpp_props_url="https://llama.test/props",
        httpx_client=httpx_client,
        provider_type=ProviderType.LLAMA_CPP,
    )

    assert await provider.get_available_models() == []

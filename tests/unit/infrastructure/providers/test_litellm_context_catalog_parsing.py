"""Tests for LiteLLM catalog bare-key parsing: `_resolve_positive_int` and `_parse_bare_key_catalog`."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.domain.value_objects.model_metadata import LiteLLMCapabilitySignals
from filomesa.infrastructure.providers.litellm_context_catalog import (
    DEFAULT_LITELLM_CATALOG_URL,
    LiteLLMContextCatalogClient,
    _parse_bare_key_catalog,
    _resolve_positive_int,
)

_SAMPLE_CATALOG = {
    "gpt-4o": {"max_input_tokens": 128000, "mode": "chat", "input_cost_per_token": 0.000005},
    "gpt-3.5-turbo": {"max_input_tokens": 16385, "mode": "chat"},
    "azure/gpt-4o": {"max_input_tokens": 128000, "mode": "chat"},
    "text-embedding-ada-002": {"max_input_tokens": 8191, "mode": "embedding"},
    "sample_spec": "this is a marker, not a model entry",
    "zero-limit-model": {"max_input_tokens": 0, "mode": "chat"},
    "negative-limit-model": {"max_input_tokens": -1, "mode": "chat"},
    "missing-limit-model": {"mode": "chat"},
    "bool-limit-model": {"max_input_tokens": True, "mode": "chat"},
    "string-limit-model": {"max_input_tokens": "128000", "mode": "chat"},
    "fractional-limit-model": {"max_input_tokens": 128000.5, "mode": "chat"},
    "capability-only-model": {
        "mode": "chat",
        "supports_vision": False,
        "supports_audio_output": True,
        "supports_reasoning": True,
    },
    "invalid-capability-model": {
        "mode": "chat",
        "supports_vision": "true",
        "supports_audio_input": True,
        "supports_reasoning": "false",
    },
    "embedding-capability-model": {"mode": "embedding", "supports_vision": True},
    "azure/capability-model": {"mode": "chat", "supports_vision": True},
    "Display Name": {"mode": "chat", "supports_vision": True},
}


@pytest.fixture
def httpx_client() -> MagicMock:
    client = MagicMock(spec=httpx2.AsyncClient)
    client.get = AsyncMock()
    return client


def _json_response(payload: object, *, content_length: int | None = None) -> MagicMock:
    response = MagicMock()
    response.json.return_value = payload
    response.raise_for_status.return_value = None
    body = json.dumps(payload).encode()
    response.content = body if content_length is None else b"x" * content_length
    return response


class TestBareKeyParsing:
    """Literal expected-value table for catalog parsing and eligibility-independent key rules."""

    @pytest.mark.asyncio
    async def test_default_fetch_url_is_litellm_upstream(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        await client.get_max_input_tokens("gpt-4o")

        called_url = httpx_client.get.call_args.args[0]
        assert called_url == DEFAULT_LITELLM_CATALOG_URL

    @pytest.mark.asyncio
    async def test_bare_key_chat_mode_positive_int_is_extracted(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("gpt-4o") == 128000
        assert await client.get_max_input_tokens("gpt-3.5-turbo") == 16385

    @pytest.mark.asyncio
    async def test_provider_prefixed_key_is_excluded(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("azure/gpt-4o") is None

    @pytest.mark.asyncio
    async def test_non_chat_mode_entry_is_excluded(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("text-embedding-ada-002") is None

    @pytest.mark.asyncio
    async def test_non_dict_entry_is_skipped(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("sample_spec") is None

    @pytest.mark.asyncio
    async def test_zero_max_input_tokens_is_excluded(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("zero-limit-model") is None

    @pytest.mark.asyncio
    async def test_negative_max_input_tokens_is_excluded(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("negative-limit-model") is None

    @pytest.mark.asyncio
    async def test_missing_max_input_tokens_is_excluded(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("missing-limit-model") is None

    @pytest.mark.parametrize("model_id", ["bool-limit-model", "string-limit-model", "fractional-limit-model"])
    @pytest.mark.asyncio
    async def test_non_integer_max_input_tokens_are_excluded(self, httpx_client: MagicMock, model_id: str) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens(model_id) is None

    @pytest.mark.asyncio
    async def test_unknown_key_is_none(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_max_input_tokens("does-not-exist") is None

    @pytest.mark.asyncio
    async def test_capability_only_entry_is_kept_without_max_input_tokens(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_capabilities("capability-only-model") == LiteLLMCapabilitySignals(
            supports_vision=False, supports_audio_output=True, supports_reasoning=True
        )

    @pytest.mark.asyncio
    async def test_invalid_capability_is_unknown_without_discarding_valid_sibling(
        self, httpx_client: MagicMock
    ) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_capabilities("invalid-capability-model") == LiteLLMCapabilitySignals(
            supports_audio_input=True
        )

    @pytest.mark.asyncio
    async def test_prefixed_non_chat_and_display_name_keys_do_not_fuzzy_match(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        assert await client.get_capabilities("azure/capability-model") is None
        assert await client.get_capabilities("embedding-capability-model") is None
        assert await client.get_capabilities("provider-capability-model") is None


class TestResolvePositiveInt:
    """Direct unit coverage for the bare-int/bool/negative/zero filter."""

    @pytest.mark.parametrize(
        ("value", "expected"),
        [
            (True, None),
            (False, None),
            ("128000", None),
            (128000.5, None),
            (0, None),
            (-1, None),
            (128000, 128000),
        ],
    )
    def test_resolve_positive_int(self, value: object, expected: int | None) -> None:
        assert _resolve_positive_int(value) == expected


class TestParseBareKeyCatalog:
    def test_non_dict_top_level_returns_empty(self) -> None:
        assert _parse_bare_key_catalog(["not", "a", "dict"]) == ({}, {})

    def test_non_string_key_fails_adapter_validation_and_returns_empty(self) -> None:
        """A non-str key fails the dict[str, object] adapter, exercising the ValidationError branch."""
        assert _parse_bare_key_catalog({1: {"max_input_tokens": 128000, "mode": "chat"}}) == ({}, {})

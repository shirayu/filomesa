"""Tests for LiteLLMContextCatalogClient: fetch, TTL cache, and bare-key parsing."""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import httpx2
import pytest
from pydantic import ValidationError

from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRecord
from filomesa.infrastructure.providers.litellm_context_catalog import (
    DEFAULT_LITELLM_CATALOG_URL,
    LiteLLMContextCatalogClient,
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


class TestFetchFailureNormalization:
    """Every fetch/parse failure mode normalizes to an empty catalog, never raises."""

    @pytest.mark.asyncio
    async def test_timeout_normalizes_to_empty_catalog(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.side_effect = httpx2.TimeoutException("timed out")

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_unreachable_normalizes_to_empty_catalog(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.side_effect = httpx2.ConnectError("connection refused")

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_http_error_status_normalizes_to_empty_catalog(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        response = MagicMock()
        response.raise_for_status.side_effect = httpx2.HTTPStatusError("500", request=MagicMock(), response=MagicMock())
        httpx_client.get.return_value = response

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_invalid_json_normalizes_to_empty_catalog(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.content = b"not json"
        response.json.side_effect = ValueError("invalid json")
        httpx_client.get.return_value = response

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_schema_mismatch_normalizes_to_empty_catalog(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(["not", "a", "dict"])

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_oversized_response_normalizes_to_empty_catalog(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG, content_length=17 * 1024 * 1024)

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_unexpected_parse_exception_normalizes_to_empty_catalog(self, httpx_client: MagicMock) -> None:
        """An unexpected exception raised while parsing the schema must not fail model listing."""
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        with patch(
            "filomesa.infrastructure.providers.litellm_context_catalog._parse_bare_key_catalog",
            side_effect=RuntimeError("unexpected schema shape"),
        ):
            assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_entry_validation_failure_normalizes_to_empty_catalog(
        self, httpx_client: MagicMock, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response({"gpt-4o": {"max_input_tokens": 128000, "mode": "chat"}})
        validation_error = ValidationError.from_exception_data(
            title="_LiteLLMModelEntry",
            line_errors=[{"type": "int_type", "loc": ("max_input_tokens",), "input": "invalid"}],
        )
        monkeypatch.setattr(
            "filomesa.infrastructure.providers.litellm_context_catalog._LiteLLMModelEntry.model_validate",
            MagicMock(side_effect=validation_error),
        )

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_cancelled_error_propagates(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.side_effect = asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            await client.get_max_input_tokens("gpt-4o")


class TestTtlCacheAndSingleFlight:
    @pytest.mark.asyncio
    async def test_second_call_within_ttl_does_not_refetch(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        await client.get_max_input_tokens("gpt-4o")
        await client.get_max_input_tokens("gpt-3.5-turbo")

        assert httpx_client.get.await_count == 1

    @pytest.mark.asyncio
    async def test_stale_value_is_not_reused_after_refresh_failure(self, httpx_client: MagicMock) -> None:
        """Refresh failure normalizes to unknown, not the last successful cache."""
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)
        assert await client.get_max_input_tokens("gpt-4o") == 128000

        client._cached_at = time.monotonic() - (24 * 60 * 60)  # force TTL expiry without waiting 6h
        httpx_client.get.side_effect = httpx2.TimeoutException("timed out")

        assert await client.get_max_input_tokens("gpt-4o") is None

    @pytest.mark.asyncio
    async def test_concurrent_refreshes_collapse_to_one_fetch(self, httpx_client: MagicMock) -> None:
        release = asyncio.Event()
        started = asyncio.Event()

        async def _slow_get(*_args: object, **_kwargs: object) -> MagicMock:
            started.set()
            await release.wait()
            return _json_response(_SAMPLE_CATALOG)

        httpx_client.get.side_effect = _slow_get
        client = LiteLLMContextCatalogClient(httpx_client)

        task1 = asyncio.create_task(client.get_max_input_tokens("gpt-4o"))
        await started.wait()
        task2 = asyncio.create_task(client.get_max_input_tokens("gpt-3.5-turbo"))
        release.set()
        result1, result2 = await asyncio.gather(task1, task2)

        assert result1 == 128000
        assert result2 == 16385
        assert httpx_client.get.await_count == 1

    @pytest.mark.asyncio
    async def test_custom_ttl_expires_before_default(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client, ttl_seconds=1)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)
        assert await client.get_max_input_tokens("gpt-4o") == 128000

        client._cached_at = time.monotonic() - 2
        assert await client.get_max_input_tokens("gpt-4o") == 128000
        assert httpx_client.get.await_count == 2

    @pytest.mark.asyncio
    async def test_set_ttl_seconds_applies_to_subsequent_freshness_checks(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)
        assert await client.get_max_input_tokens("gpt-4o") == 128000

        client.set_ttl_seconds(1)
        client._cached_at = time.monotonic() - 2
        assert await client.get_max_input_tokens("gpt-4o") == 128000
        assert httpx_client.get.await_count == 2

    @pytest.mark.asyncio
    async def test_custom_fetch_url_is_used(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client, fetch_url="https://example.test/catalog.json")
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        await client.get_max_input_tokens("gpt-4o")

        called_url = httpx_client.get.call_args.args[0]
        assert called_url == "https://example.test/catalog.json"


class TestSetFetchUrl:
    @pytest.mark.asyncio
    async def test_changing_fetch_url_invalidates_cache_and_refetches(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)
        assert await client.get_max_input_tokens("gpt-4o") == 128000

        client.set_fetch_url("https://example.test/updated-catalog.json")
        httpx_client.get.return_value = _json_response({"gpt-4o": {"max_input_tokens": 999, "mode": "chat"}})

        assert await client.get_max_input_tokens("gpt-4o") == 999
        assert httpx_client.get.call_args.args[0] == "https://example.test/updated-catalog.json"
        assert httpx_client.get.await_count == 2

    @pytest.mark.asyncio
    async def test_setting_same_fetch_url_does_not_invalidate_cache(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)
        assert await client.get_max_input_tokens("gpt-4o") == 128000

        client.set_fetch_url(DEFAULT_LITELLM_CATALOG_URL)
        await client.get_max_input_tokens("gpt-4o")

        assert httpx_client.get.await_count == 1

    @pytest.mark.asyncio
    async def test_persisted_cache_from_previous_url_is_not_restored(self, httpx_client: MagicMock) -> None:
        record = LiteLLMCatalogCacheRecord(
            catalog={"gpt-4o": 128000},
            fetched_at=datetime.now(UTC) - timedelta(minutes=5),
            fetch_url="https://example.test/old-catalog.json",
        )
        client = LiteLLMContextCatalogClient(
            httpx_client,
            fetch_url="https://example.test/new-catalog.json",
            initial_cache=record,
        )
        httpx_client.get.return_value = _json_response({"gpt-4o": {"max_input_tokens": 999, "mode": "chat"}})

        assert await client.get_max_input_tokens("gpt-4o") == 999
        assert httpx_client.get.call_args.args[0] == "https://example.test/new-catalog.json"

    @pytest.mark.asyncio
    async def test_inflight_old_url_result_is_discarded_after_url_change(self, httpx_client: MagicMock) -> None:
        started = asyncio.Event()
        release = asyncio.Event()

        async def _get(url: str, **_kwargs: object) -> MagicMock:
            if url == DEFAULT_LITELLM_CATALOG_URL:
                started.set()
                await release.wait()
                return _json_response({"gpt-4o": {"max_input_tokens": 128000, "mode": "chat"}})
            return _json_response({"gpt-4o": {"max_input_tokens": 999, "mode": "chat"}})

        httpx_client.get.side_effect = _get
        client = LiteLLMContextCatalogClient(httpx_client)
        lookup = asyncio.create_task(client.get_max_input_tokens("gpt-4o"))
        await started.wait()

        client.set_fetch_url("https://example.test/new-catalog.json")
        release.set()

        assert await lookup == 999
        assert httpx_client.get.await_count == 2


class TestPersistentCache:
    """Persistent records restore only while their original fetch remains within the TTL."""

    @pytest.mark.asyncio
    async def test_fresh_persisted_record_is_used_without_fetching(self, httpx_client: MagicMock) -> None:
        record = LiteLLMCatalogCacheRecord(
            catalog={"gpt-4o": 128000},
            fetched_at=datetime.now(UTC) - timedelta(minutes=5),
            fetch_url=DEFAULT_LITELLM_CATALOG_URL,
        )
        client = LiteLLMContextCatalogClient(httpx_client, initial_cache=record)

        assert await client.get_max_input_tokens("gpt-4o") == 128000
        httpx_client.get.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_stale_persisted_record_is_not_used(self, httpx_client: MagicMock) -> None:
        record = LiteLLMCatalogCacheRecord(
            catalog={"gpt-4o": 128000},
            fetched_at=datetime.now(UTC) - timedelta(hours=7),
            fetch_url=DEFAULT_LITELLM_CATALOG_URL,
        )
        client = LiteLLMContextCatalogClient(httpx_client, initial_cache=record)
        httpx_client.get.return_value = _json_response({"gpt-4o": {"max_input_tokens": 999, "mode": "chat"}})

        assert await client.get_max_input_tokens("gpt-4o") == 999
        httpx_client.get.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_successful_fetch_exposes_persistence_candidate(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)

        await client.get_max_input_tokens("gpt-4o")

        candidate = client.get_persistence_candidate()
        assert candidate is not None
        assert candidate.catalog == {"gpt-4o": 128000, "gpt-3.5-turbo": 16385}
        assert candidate.fetch_url == DEFAULT_LITELLM_CATALOG_URL
        client.mark_persistence_saved(candidate)
        assert client.get_persistence_candidate() is None

    @pytest.mark.asyncio
    async def test_stale_persisted_record_clears_cache_when_nothing_cached_yet(self, httpx_client: MagicMock) -> None:
        """A stale record restored before any successful fetch must reset the cache to empty, not leave it untouched."""
        record = LiteLLMCatalogCacheRecord(
            catalog={"gpt-4o": 128000},
            fetched_at=datetime.now(UTC) - timedelta(hours=7),
            fetch_url=DEFAULT_LITELLM_CATALOG_URL,
        )
        client = LiteLLMContextCatalogClient(httpx_client, initial_cache=record)

        assert client._cache == {}
        assert client._cached_at is None

    def test_stale_persisted_record_does_not_clear_an_existing_cached_fetch(self, httpx_client: MagicMock) -> None:
        """A stale record restored after a successful fetch must leave the existing cache untouched.

        `_cached_at` is set directly (rather than via a prior successful fetch) so that
        `_cached_fetched_at` stays `None`; this reaches the `age_seconds >= ttl` branch
        without being short-circuited by the newer-record-already-cached check above it.
        """
        client = LiteLLMContextCatalogClient(httpx_client)
        client._cache = {"gpt-4o": 128000}
        client._cached_at = time.monotonic()

        stale = LiteLLMCatalogCacheRecord(
            catalog={"gpt-4o": 999},
            fetched_at=datetime.now(UTC) - timedelta(hours=7),
            fetch_url=DEFAULT_LITELLM_CATALOG_URL,
        )
        client.restore_persisted_cache(stale)

        assert client._cache == {"gpt-4o": 128000}

    def test_older_persisted_record_does_not_override_a_newer_cached_fetch(self, httpx_client: MagicMock) -> None:
        newer = LiteLLMCatalogCacheRecord(
            catalog={"gpt-4o": 128000},
            fetched_at=datetime.now(UTC),
            fetch_url=DEFAULT_LITELLM_CATALOG_URL,
        )
        client = LiteLLMContextCatalogClient(httpx_client, initial_cache=newer)
        assert client._cache == {"gpt-4o": 128000}

        older = LiteLLMCatalogCacheRecord(
            catalog={"gpt-4o": 999},
            fetched_at=datetime.now(UTC) - timedelta(minutes=5),
            fetch_url=DEFAULT_LITELLM_CATALOG_URL,
        )
        client.restore_persisted_cache(older)

        assert client._cache == {"gpt-4o": 128000}

    @pytest.mark.asyncio
    async def test_mark_persistence_saved_with_a_different_record_keeps_the_candidate(
        self, httpx_client: MagicMock
    ) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)
        await client.get_max_input_tokens("gpt-4o")

        candidate = client.get_persistence_candidate()
        assert candidate is not None
        unrelated = LiteLLMCatalogCacheRecord(
            catalog={"other-model": 1},
            fetched_at=datetime.now(UTC),
            fetch_url=DEFAULT_LITELLM_CATALOG_URL,
        )

        client.mark_persistence_saved(unrelated)

        assert client.get_persistence_candidate() == candidate

    @pytest.mark.asyncio
    async def test_forced_refresh_bypasses_ttl(self, httpx_client: MagicMock) -> None:
        client = LiteLLMContextCatalogClient(httpx_client)
        httpx_client.get.return_value = _json_response(_SAMPLE_CATALOG)
        await client.get_max_input_tokens("gpt-4o")
        httpx_client.get.return_value = _json_response({"gpt-4o": {"max_input_tokens": 999, "mode": "chat"}})

        record = await client.refresh()

        assert record is not None
        assert await client.get_max_input_tokens("gpt-4o") == 999
        assert httpx_client.get.await_count == 2

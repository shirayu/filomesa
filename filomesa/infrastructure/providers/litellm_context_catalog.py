"""LiteLLM `model_prices_and_context_window.json` catalog client with TTL cache.

Best-effort auxiliary data source, mirroring the normalization pattern in
`model_manager.py`'s `get_performance_stats`: fetch, parse, and cache failures
are logged and normalized to an empty catalog rather than raised, so a LiteLLM
outage never fails model-list retrieval.
"""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import cast

import httpx2
from pydantic import BaseModel, StrictBool, StrictInt, StrictStr, TypeAdapter, ValidationError, field_validator

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.repositories.litellm_catalog_cache_repository import LiteLLMCatalogCacheRecord
from filomesa.domain.value_objects.identifiers import ProviderModelId, TokenCount
from filomesa.domain.value_objects.model_metadata import LiteLLMCapabilitySignals
from filomesa.infrastructure.config.provider_defaults import (
    LITELLM_CATALOG_CONNECT_TIMEOUT_SECONDS,
    LITELLM_CATALOG_READ_TIMEOUT_SECONDS,
)
from filomesa.infrastructure.logging import get_logger

logger = get_logger(__name__)

_RAW_CATALOG_ADAPTER: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])

DEFAULT_LITELLM_CATALOG_URL = SystemConfigDefaults.LITELLM_CATALOG_FETCH_URL
DEFAULT_LITELLM_CATALOG_TTL_SECONDS = SystemConfigDefaults.LITELLM_CATALOG_TTL_SECONDS

_MAX_RESPONSE_SIZE_BYTES = 16 * 1024 * 1024
_CHAT_MODE = "chat"


class _LiteLLMModelEntry(BaseModel):
    """Subset of a LiteLLM catalog entry consumed here; price fields are ignored.

    Capability flags are optional strict booleans: an explicit ``false`` is a
    declaration of non-support, while a missing flag is no declaration at
    all. Invalid values are normalized to ``None`` per field. This keeps a
    valid capability declaration in the same entry usable without coercing an
    invalid sibling value.
    """

    max_input_tokens: StrictInt | None = None
    mode: StrictStr | None = None
    supports_vision: StrictBool | None = None
    supports_audio_input: StrictBool | None = None
    supports_audio_output: StrictBool | None = None
    supports_reasoning: StrictBool | None = None

    @field_validator("max_input_tokens", mode="before")
    @classmethod
    def _normalize_max_input_tokens(cls, value: object) -> object:
        return value if type(value) is int else None

    @field_validator("mode", mode="before")
    @classmethod
    def _normalize_mode(cls, value: object) -> object:
        return value if type(value) is str else None

    @field_validator(
        "supports_vision", "supports_audio_input", "supports_audio_output", "supports_reasoning", mode="before"
    )
    @classmethod
    def _normalize_capability_flag(cls, value: object) -> object:
        return value if type(value) is bool else None


def _resolve_positive_int(value: object) -> TokenCount | None:
    if isinstance(value, bool):
        return None
    if not isinstance(value, int):
        return None
    if value <= 0:
        return None
    return value


def _parse_chat_entry(
    value: object,
) -> tuple[TokenCount | None, LiteLLMCapabilitySignals | None] | None:
    if not isinstance(value, dict):
        return None
    try:
        entry = _LiteLLMModelEntry.model_validate(value)
    except ValidationError:
        return None
    if entry.mode != _CHAT_MODE:
        return None
    tokens = _resolve_positive_int(entry.max_input_tokens)
    capabilities = LiteLLMCapabilitySignals.model_validate(entry.model_dump())
    return tokens, capabilities if capabilities.model_dump(exclude_none=True) else None


def _parse_bare_key_catalog(
    raw_json: object,
) -> tuple[dict[str, TokenCount], dict[str, LiteLLMCapabilitySignals]]:
    """Parse the raw LiteLLM JSON into bare-key input-limit and capability maps.

    Only keys without ``/`` (no provider prefix, e.g. ``azure/gpt-4o``) and
    entries whose ``mode`` is ``"chat"`` are kept. Non-dict entries (such as
    LiteLLM's ``sample_spec`` marker) are skipped. The token map keeps
    entries with a positive ``max_input_tokens``; the capability map keeps
    entries declaring at least one capability boolean, including entries
    without ``max_input_tokens``.
    """
    if not isinstance(raw_json, dict):
        return {}, {}
    try:
        raw_entries = _RAW_CATALOG_ADAPTER.validate_python(raw_json)
    except ValidationError:
        return {}, {}

    catalog: dict[str, TokenCount] = {}
    capabilities: dict[str, LiteLLMCapabilitySignals] = {}
    for key, value in raw_entries.items():
        if "/" in key:
            continue
        parsed_entry = _parse_chat_entry(value)
        if parsed_entry is None:
            continue
        tokens, capability_signals = parsed_entry
        if tokens is not None:
            catalog[key] = tokens
        if capability_signals is not None:
            capabilities[key] = capability_signals
    return catalog, capabilities


class LiteLLMContextCatalogClient:
    """Fetches and caches the LiteLLM catalog for bare-key input-limit and capability lookups.

    Eligibility (whether a provider's model may be matched against this
    catalog at all) is decided by callers before calling `get_max_input_tokens`
    or `get_capabilities`; this client only owns fetch, parse, and cache.
    """

    def __init__(
        self,
        httpx_client: httpx2.AsyncClient,
        *,
        fetch_url: str = DEFAULT_LITELLM_CATALOG_URL,
        ttl_seconds: int = DEFAULT_LITELLM_CATALOG_TTL_SECONDS,
        initial_cache: LiteLLMCatalogCacheRecord | None = None,
    ) -> None:
        self._httpx_client = httpx_client
        self._fetch_url = fetch_url
        self._ttl_seconds = ttl_seconds
        self._cache: dict[str, TokenCount] = {}
        self._capability_cache: dict[str, LiteLLMCapabilitySignals] = {}
        self._cached_at: float | None = None
        self._cached_fetched_at: datetime | None = None
        self._pending_persistence: LiteLLMCatalogCacheRecord | None = None
        self._refresh_lock = asyncio.Lock()
        self._cache_generation = 0
        self.restore_persisted_cache(initial_cache)

    def set_fetch_url(self, fetch_url: str) -> None:
        """Update the fetch URL and invalidate the cache so the next lookup refetches from it."""
        if fetch_url == self._fetch_url:
            return
        self._fetch_url = fetch_url
        self._cache = {}
        self._capability_cache = {}
        self._cached_at = None
        self._cached_fetched_at = None
        self._pending_persistence = None
        self._cache_generation += 1

    def set_ttl_seconds(self, ttl_seconds: int) -> None:
        """Update the cache TTL used for both freshness checks and persisted-cache restoration."""
        self._ttl_seconds = ttl_seconds

    def restore_persisted_cache(self, record: LiteLLMCatalogCacheRecord | None) -> None:
        """Restore only a cache record that remains within the configured TTL."""
        if record is None:
            return
        if record.fetch_url != self._fetch_url:
            return
        if self._cached_fetched_at is not None and self._cached_fetched_at >= record.fetched_at:
            return
        age_seconds = max(0.0, (datetime.now(UTC) - record.fetched_at).total_seconds())
        if age_seconds >= self._ttl_seconds:
            if self._cached_at is None:
                self._cache = {}
                self._capability_cache = {}
            return
        self._cache = dict(record.catalog)
        self._capability_cache = dict(record.capabilities)
        self._cached_at = time.monotonic() - age_seconds
        self._cached_fetched_at = record.fetched_at
        self._pending_persistence = None

    def get_persistence_candidate(self) -> LiteLLMCatalogCacheRecord | None:
        """Return a successful fetch waiting for durable persistence."""
        return self._pending_persistence

    def mark_persistence_saved(self, record: LiteLLMCatalogCacheRecord) -> None:
        """Clear a candidate only when it still refers to the same fetch."""
        if self._pending_persistence == record:
            self._pending_persistence = None

    async def refresh(self) -> LiteLLMCatalogCacheRecord | None:
        """Force a single-flight fetch, bypassing the normal TTL check."""
        async with self._refresh_lock:
            return await self._refresh_locked()

    async def get_max_input_tokens(self, provider_local_id: ProviderModelId) -> TokenCount | None:
        """Return the cached LiteLLM `max_input_tokens` for a bare provider-local key, or None."""
        catalog, _ = await self._get_catalog()
        return catalog.get(provider_local_id)

    async def get_capabilities(self, provider_local_id: ProviderModelId) -> LiteLLMCapabilitySignals | None:
        """Return the cached LiteLLM capability signals for a bare provider-local key, or None."""
        _, capabilities = await self._get_catalog()
        return capabilities.get(provider_local_id)

    async def _get_catalog(self) -> tuple[dict[str, TokenCount], dict[str, LiteLLMCapabilitySignals]]:
        if self._cached_at is not None and (time.monotonic() - self._cached_at) < self._ttl_seconds:
            return self._cache, self._capability_cache

        async with self._refresh_lock:
            # Re-check after acquiring the lock: a concurrent caller may have
            # already refreshed while this one waited (single-flight refresh).
            if self._cached_at is not None and (time.monotonic() - self._cached_at) < self._ttl_seconds:
                return self._cache, self._capability_cache

            await self._refresh_locked()
            return self._cache, self._capability_cache

    async def _refresh_locked(self) -> LiteLLMCatalogCacheRecord | None:
        while True:
            fetch_url = self._fetch_url
            generation = self._cache_generation
            catalog, capabilities, succeeded = await self._fetch_catalog(fetch_url)
            if generation != self._cache_generation:
                continue

            fetched_at = datetime.now(UTC)
            self._cache = catalog
            self._capability_cache = capabilities
            self._cached_at = time.monotonic()
            self._cached_fetched_at = fetched_at
            self._pending_persistence = (
                LiteLLMCatalogCacheRecord(
                    catalog=catalog,
                    capabilities=capabilities,
                    fetched_at=fetched_at,
                    fetch_url=fetch_url,
                )
                if succeeded
                else None
            )
            return self._pending_persistence

    async def _fetch_catalog(
        self, fetch_url: str
    ) -> tuple[dict[str, TokenCount], dict[str, LiteLLMCapabilitySignals], bool]:
        """Fetch and parse the catalog; failures normalize to empty maps (never raised)."""
        try:
            response = await self._httpx_client.get(
                fetch_url,
                timeout=httpx2.Timeout(
                    connect=LITELLM_CATALOG_CONNECT_TIMEOUT_SECONDS,
                    read=LITELLM_CATALOG_READ_TIMEOUT_SECONDS,
                    write=None,
                    pool=None,
                ),
            )
            response.raise_for_status()
            content = response.content
            if len(content) > _MAX_RESPONSE_SIZE_BYTES:
                logger.warning(f"LiteLLM catalog response exceeded max size, skipping: {len(content)} bytes")
                return {}, {}, False
            raw_json: object = response.json()
        except asyncio.CancelledError:
            raise
        except httpx2.TimeoutException as e:
            logger.warning(f"Timeout while fetching LiteLLM catalog: {e}")
            return {}, {}, False
        except (httpx2.HTTPError, ValueError) as e:
            logger.warning(f"Failed to fetch or parse LiteLLM catalog: {e}")
            return {}, {}, False

        try:
            if not isinstance(raw_json, dict):
                logger.warning("LiteLLM catalog response has an unexpected top-level schema")
                return {}, {}, False
            catalog, capabilities = _parse_bare_key_catalog(cast(object, raw_json))
            return catalog, capabilities, True
        except Exception as e:  # noqa: BLE001 - unexpected schema shape must not fail model list retrieval
            logger.warning(f"Failed to parse LiteLLM catalog schema: {e}")
            return {}, {}, False

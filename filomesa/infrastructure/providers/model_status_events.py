"""Parsing of llama-swap ``modelStatus`` SSE events into ready IDs, startup state, and catalog identity."""

from __future__ import annotations

import asyncio
import math
from collections.abc import AsyncGenerator
from typing import Any

import httpx2
from pydantic import BaseModel, Field, StrictBool, StrictInt, StrictStr, TypeAdapter, ValidationError

from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.model_status import ModelLoadingStatus
from filomesa.infrastructure.logging import get_logger

logger = get_logger(__name__)


class _ModelStatusEntry(BaseModel):
    """Pinned upstream ``apiModel`` fields; optional collections may be omitted or null."""

    provider_model_id: ProviderModelId = Field(validation_alias="id")
    name: StrictStr
    description: StrictStr
    state: StrictStr
    unlisted: StrictBool
    peer_id: StrictStr = Field(validation_alias="peerID")
    aliases: list[StrictStr] | None = None
    capabilities: dict[StrictStr, StrictBool] | None = None
    context_length: StrictInt | None = None
    # Optional startup telemetry is sanitized separately and never invalidates the entry.
    loading_progress: Any = Field(default=None, validation_alias="loadingProgress")
    loading_message: Any = Field(default=None, validation_alias="loadingMessage")

    def sanitized_progress(self) -> float | None:
        """Return the upstream fraction only when it is a finite JSON number within 0..1."""
        value = self.loading_progress
        if isinstance(value, bool) or not isinstance(value, int | float):
            return None
        # Range-check before any float conversion: math.isfinite raises OverflowError on huge ints.
        if not 0 <= value <= 1 or not math.isfinite(value):
            return None
        return float(value)

    def sanitized_message(self) -> str | None:
        """Return nonempty string text, or None."""
        value = self.loading_message
        return value if isinstance(value, str) and value else None


type CatalogIdentity = tuple[
    tuple[str, str, str, str, bool, tuple[str, ...], tuple[tuple[str, bool], ...], int],
    ...,
]
"""Normalized observable catalog identity, independent of runtime state."""


class _ModelStatusEnvelope(BaseModel):
    type: str
    data: str


class ParsedModelStatus(BaseModel):
    ready_model_ids: list[ProviderModelId]
    loading_models: list[ModelLoadingStatus]
    identity: CatalogIdentity
    local_model_ids: frozenset[ProviderModelId] = frozenset()
    """IDs and aliases of local entries (empty ``peerID``); only these are affected by an upstream pause."""


class _PauseChangedPayload(BaseModel):
    paused: StrictBool


def parse_pause_changed_line(line: str) -> bool | None:
    """Parse one SSE data line into a confirmed paused value, or None to ignore it.

    Anything that is not a well-formed ``pauseChanged`` envelope carrying exactly
    ``{"paused": <bool>}`` is ignored so the prior confirmed value is never altered.
    """
    line = line.strip()
    if not line.startswith("data:"):
        return None
    try:
        envelope = _ModelStatusEnvelope.model_validate_json(line[len("data:") :].strip())
        if envelope.type != "pauseChanged":
            return None
        return _PauseChangedPayload.model_validate_json(envelope.data).paused
    except ValidationError, ValueError:
        return None


def parse_model_status_line(line: str) -> ParsedModelStatus | None:
    """Parse one SSE data line into ready IDs and catalog identity, or None to skip."""
    line = line.strip()
    if not line.startswith("data:"):
        return None
    raw = line[len("data:") :].strip()
    try:
        envelope = _ModelStatusEnvelope.model_validate_json(raw)
    except ValidationError, ValueError:
        return None
    if envelope.type != "modelStatus":
        return None
    try:
        entries = TypeAdapter(list[_ModelStatusEntry]).validate_json(envelope.data)
    except ValidationError, ValueError:
        return None
    keys = [(e.peer_id, e.provider_model_id) for e in entries]
    if len(set(keys)) != len(keys):
        return None
    identity: CatalogIdentity = tuple(
        sorted(
            (
                e.peer_id,
                e.provider_model_id,
                e.name,
                e.description,
                e.unlisted,
                tuple(sorted(set(e.aliases or []))),
                tuple(sorted((e.capabilities or {}).items())),
                e.context_length or 0,
            )
            for e in entries
        )
    )
    ready_entries = [e for e in entries if e.state == "ready"]
    return ParsedModelStatus(
        ready_model_ids=[e.provider_model_id for e in ready_entries],
        loading_models=_select_loading(entries, {e.provider_model_id for e in ready_entries}),
        identity=identity,
        local_model_ids=frozenset(
            name for e in entries if e.peer_id == "" for name in (e.provider_model_id, *(e.aliases or []))
        ),
    )


def _select_loading(entries: list[_ModelStatusEntry], ready_ids: set[ProviderModelId]) -> list[ModelLoadingStatus]:
    """Pick one starting entry per provider-local ID, skipping IDs that are ready.

    Collisions across peers select the entry with the smallest peer ID as a whole,
    so telemetry from different entries is never combined.
    """
    selected: dict[ProviderModelId, _ModelStatusEntry] = {}
    for entry in entries:
        if entry.state != "starting" or entry.provider_model_id in ready_ids:
            continue
        current = selected.get(entry.provider_model_id)
        if current is None or entry.peer_id < current.peer_id:
            selected[entry.provider_model_id] = entry
    return [
        ModelLoadingStatus(
            provider_model_id=entry.provider_model_id,
            progress_fraction=entry.sanitized_progress(),
            message=entry.sanitized_message(),
        )
        for entry in sorted(selected.values(), key=lambda e: e.provider_model_id)
    ]


async def iter_lines_with_timeout(
    response: httpx2.Response,
    timeout: float,
) -> AsyncGenerator[str]:
    """Yield lines from an httpx2 streaming response with a per-line timeout."""
    aiter = response.aiter_lines()
    while True:
        try:
            async with asyncio.timeout(timeout):
                try:
                    line = await aiter.__anext__()
                except StopAsyncIteration:
                    return
        except TimeoutError:
            logger.debug("SSE line read idle timeout; reconnecting")
            return
        yield line

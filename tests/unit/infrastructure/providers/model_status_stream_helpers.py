"""Shared fixtures for llama-swap model-status stream tests."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import AsyncMock, MagicMock

from filomesa.domain.value_objects.identifiers import ProviderModelId


def entry(provider_model_id: ProviderModelId, state: str, **overrides: Any) -> dict[str, Any]:
    """Complete upstream ``apiModel`` entry with only the required fields."""
    payload: dict[str, Any] = {
        "id": provider_model_id,
        "name": "",
        "description": "",
        "state": state,
        "unlisted": False,
        "peerID": "",
    }
    payload.update(overrides)
    return payload


def cancelled_context_manager() -> MagicMock:
    """Context manager whose __aenter__ raises CancelledError."""
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(side_effect=asyncio.CancelledError)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def make_stream_response(lines: list[str]) -> MagicMock:
    """Build a mock httpx2 streaming response whose aiter_lines yields `lines`."""

    async def _aiter_lines() -> AsyncIterator[str]:
        for line in lines:
            yield line

    response = MagicMock()
    response.raise_for_status = MagicMock(return_value=None)
    response.aiter_lines = _aiter_lines

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=response)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def make_stalled_stream_response(lines: list[str]) -> MagicMock:
    """Build a mock stream that yields `lines` and then remains open without more data."""

    async def _aiter_lines() -> AsyncIterator[str]:
        for line in lines:
            yield line
        await asyncio.Event().wait()

    response = MagicMock()
    response.raise_for_status = MagicMock(return_value=None)
    response.aiter_lines = _aiter_lines

    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=response)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def model_status_line(models: list[dict[str, Any]]) -> str:

    inner = json.dumps(models)
    outer = json.dumps({"type": "modelStatus", "data": inner})
    return f"data: {outer}"


def pairs(results: list[Any]) -> list[tuple[list[str], bool]]:
    return [(list(r.ready_model_ids), r.catalog_refresh_required) for r in results]

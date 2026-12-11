"""Cancellation propagation tests for model management operations."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import httpx2
import pytest

from filomesa.infrastructure.providers.model_manager import ModelManager


@pytest.mark.asyncio
async def test_get_model_state_propagates_cancellation() -> None:
    httpx_client = MagicMock(spec=httpx2.AsyncClient)
    httpx_client.get = AsyncMock(side_effect=asyncio.CancelledError)
    manager = ModelManager("https://models.test", httpx_client)

    with pytest.raises(asyncio.CancelledError):
        await manager.get_model_state("mixtral")

"""Shared fixtures for provider infrastructure tests."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from openai import AsyncOpenAI

from filomesa.infrastructure.providers.streaming_handler import StreamingChatHandler


@pytest.fixture
def mock_openai_client() -> MagicMock:
    client = MagicMock(spec=AsyncOpenAI)
    chat_api = MagicMock()
    completions_api = MagicMock()
    completions_api.create = AsyncMock()
    chat_api.completions = completions_api
    client.chat = chat_api
    return client


@pytest.fixture
def streaming_handler(mock_openai_client: MagicMock) -> StreamingChatHandler:
    return StreamingChatHandler(mock_openai_client)

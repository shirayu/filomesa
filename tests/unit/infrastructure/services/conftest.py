"""Shared fixtures for infrastructure service tests."""

import pytest

from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
from tests.unit.stubs.openai import StubLLMProvider, StubOpenAIClient


@pytest.fixture
def openai_stub() -> StubOpenAIClient:
    """Stub OpenAI client."""
    return StubOpenAIClient()


@pytest.fixture
def chat_service(openai_stub: StubOpenAIClient) -> ChatServiceImpl:
    """ChatServiceImpl instance with stubbed LLM provider."""
    provider = StubLLMProvider(openai_stub)
    return ChatServiceImpl(provider)

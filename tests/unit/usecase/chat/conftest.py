"""Shared fixtures for chat usecase tests."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from tests.unit.stubs.domain_services import StubChatService


def make_session(session_id: SessionId, user_id: UserId) -> ChatSession:
    return ChatSession(
        id=session_id,
        user_id=user_id,
        title="Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )


@pytest.fixture
def chat_service_stub() -> StubChatService:
    """Provide a stub chat service for configuring responses."""
    return StubChatService()


@pytest.fixture
def chat_domain_service(chat_service_stub: StubChatService) -> ChatDomainService:
    """Create ChatDomainService backed by the stub chat service."""
    return ChatDomainService(chat_service=chat_service_stub)


@pytest.fixture
def sample_completion_params() -> dict[str, Any]:
    """Sample completion parameters."""
    return {
        "model": "gpt-3.5-turbo",
        "messages": [{"role": "user", "content": "Hello, how are you?"}],
        "stream": False,
    }


@pytest.fixture
def sample_streaming_params() -> dict[str, Any]:
    """Sample streaming completion parameters."""
    return {
        "model": "gpt-3.5-turbo",
        "messages": [{"role": "user", "content": "Hello, how are you?"}],
        "stream": True,
    }


@pytest.fixture
def sample_completion():
    """Sample completion response."""
    return ChatCompletionResult(
        id="chatcmpl-123",
        choices=[
            {
                "finish_reason": "stop",
                "index": 0,
                "message": {"content": "I'm doing well, thank you! How can I help you today?", "role": "assistant"},
            }
        ],
        created=1677652288,
        model="gpt-3.5-turbo-0613",
        object="chat.completion",
    )


@pytest.fixture
def sample_session(session_id: SessionId, user_id: UserId) -> ChatSession:
    """Build the shared session fixture used by chat usecase tests."""
    return ChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )

"""Tests for get chat session metadata endpoint."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.presentation.api.chat_sessions_detail import get_chat_session_metadata
from filomesa.usecase.chat.get_chat_session_metadata import (
    GetChatSessionMetadataUseCase,
    GetChatSessionMetadataUseCaseResponse,
)


@pytest.fixture
def mock_get_chat_session_metadata_usecase() -> AsyncMock:
    return AsyncMock(spec=GetChatSessionMetadataUseCase)


@pytest.fixture
def sample_session(sample_user: User) -> ChatSession:
    now = datetime.now(UTC)
    assert sample_user.id is not None
    return ChatSession(
        id=uuid.uuid4(),
        user_id=sample_user.id,
        title="Important session",
        created_at=now,
        last_activity=now,
        revision=9,
    )


@pytest.mark.asyncio
async def test_get_chat_session_metadata_builds_session_response(
    mock_get_chat_session_metadata_usecase: AsyncMock,
    sample_user: User,
    sample_session: ChatSession,
) -> None:
    mock_get_chat_session_metadata_usecase.execute.return_value = GetChatSessionMetadataUseCaseResponse(
        session=sample_session,
    )

    response = await get_chat_session_metadata(
        session_id=sample_session.id,
        current_user=sample_user,
        usecase=mock_get_chat_session_metadata_usecase,
    )

    assert response.id == sample_session.id
    assert response.revision == sample_session.revision
    mock_get_chat_session_metadata_usecase.execute.assert_awaited_once()
    usecase_request = mock_get_chat_session_metadata_usecase.execute.await_args[0][0]
    assert usecase_request.session_id == sample_session.id
    assert usecase_request.user_id == sample_user.id

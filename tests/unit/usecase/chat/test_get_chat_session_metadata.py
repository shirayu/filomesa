"""Tests for GetChatSessionMetadataUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.usecase.chat.get_chat_session_metadata import (
    GetChatSessionMetadataUseCase,
    GetChatSessionMetadataUseCaseRequest,
)
from tests.unit.stubs.chat_session_repositories import StubChatSessionQueryRepository


@pytest.fixture
def chat_session_query() -> StubChatSessionQueryRepository:
    return StubChatSessionQueryRepository()


@pytest.fixture
def use_case(chat_session_query: StubChatSessionQueryRepository) -> GetChatSessionMetadataUseCase:
    return GetChatSessionMetadataUseCase(chat_session_query)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def session_id() -> uuid.UUID:
    return uuid.uuid4()


def make_session(session_id: uuid.UUID, user_id: uuid.UUID) -> ChatSession:
    now = datetime.now(UTC)
    return ChatSession(
        id=session_id,
        user_id=user_id,
        title="Canonical metadata",
        created_at=now,
        last_activity=now,
        revision=7,
    )


@pytest.mark.asyncio
async def test_get_chat_session_metadata_reads_owner_scoped_session_without_messages(
    use_case: GetChatSessionMetadataUseCase,
    chat_session_query: StubChatSessionQueryRepository,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    session = make_session(session_id, user_id)
    chat_session_query.add_session(session)

    result = await use_case.execute(GetChatSessionMetadataUseCaseRequest(session_id=session_id, user_id=user_id))

    assert result.session == session
    chat_session_query.get_session_by_id_for_user_calls.assert_called_once_with(user_id, session_id)
    chat_session_query.list_user_sessions_calls.assert_not_called()


@pytest.mark.asyncio
async def test_get_chat_session_metadata_raises_not_found_for_missing_session(
    use_case: GetChatSessionMetadataUseCase,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    with pytest.raises(AppException) as exc_info:
        await use_case.execute(GetChatSessionMetadataUseCaseRequest(session_id=session_id, user_id=user_id))

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


@pytest.mark.asyncio
async def test_get_chat_session_metadata_raises_access_denied_for_other_user(
    use_case: GetChatSessionMetadataUseCase,
    chat_session_query: StubChatSessionQueryRepository,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    chat_session_query.add_session(make_session(session_id, user_id))

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            GetChatSessionMetadataUseCaseRequest(session_id=session_id, user_id=uuid.uuid4()),
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

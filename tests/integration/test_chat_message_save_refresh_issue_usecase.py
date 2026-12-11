"""Integration tests for chat message save operations via UseCase layer.

This module tests message saving through the SaveChatMessagesUseCase
to verify proper handling of various scenarios.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.models import User
from filomesa.usecase.chat.save_chat_messages import (
    SaveChatMessagesUseCase,
    SaveChatMessagesUseCaseRequest,
)
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.message_factory import make_text_message


@pytest.fixture
def local_storage() -> FakeMediaStorage:
    """Provide an isolated media storage fake."""
    return FakeMediaStorage()


@pytest.mark.asyncio
async def test_save_messages_refresh_error_with_usecase(
    db_session: AsyncSession,
    db_user: User,
    local_storage: FakeMediaStorage,
) -> None:
    """Reproduce refresh error using actual use case and repository.

    This test simulates the production scenario where multiple messages are saved
    through the SaveChatMessagesUseCase, which may trigger the refresh error.
    """

    # Setup UnitOfWork and use case
    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    use_case = SaveChatMessagesUseCase(unit_of_work=uow, storage=local_storage, media_settings=MediaSettings())

    user_id = db_user.id
    assert user_id is not None
    # Create messages to save
    _m2 = make_text_message(MessageRole.ASSISTANT, "I am doing well, thank you!")
    _m2.generation_request = GenerationRequestSnapshot(model="gpt-4")
    _m2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=15))
    messages = [
        make_text_message(MessageRole.USER, "Hello, how are you?"),
        _m2,
        make_text_message(MessageRole.USER, "What can you help me with?"),
    ]

    # Execute the use case - this is where the error occurs in production
    request = SaveChatMessagesUseCaseRequest(
        messages=messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=None,
        session_title="Test Session",
    )

    # This should trigger the refresh error if the issue exists
    response = await use_case.execute(request)

    # Verify the results
    session_id = response.session.id
    assert len(response.saved_messages) == 3
    assert session_id is not None
    assert all(msg.id is not None for msg in response.saved_messages)
    assert all(msg.session_id == session_id for msg in response.saved_messages)
    assert all(msg.user_id == user_id for msg in response.saved_messages)


@pytest.mark.asyncio
async def test_save_messages_orders_all_batch_self_fks_before_commit(
    db_session: AsyncSession,
    db_user: User,
    local_storage: FakeMediaStorage,
) -> None:
    """Immediate self-FK checks accept a reversed batch and preserve all references."""

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    use_case = SaveChatMessagesUseCase(unit_of_work=uow, storage=local_storage, media_settings=MediaSettings())
    user_id = db_user.id
    assert user_id is not None

    source_id = uuid.uuid4()
    dependent_id = uuid.uuid4()
    source = make_text_message(MessageRole.ASSISTANT, "source", message_id=source_id)
    dependent = make_text_message(MessageRole.USER, "dependent", message_id=dependent_id)
    dependent.parent_chat_message_id = source_id
    dependent.continuation_source_message_id = source_id
    dependent.edited_source_message_id = source_id

    response = await use_case.execute(
        SaveChatMessagesUseCaseRequest(
            messages=[dependent, source],
            user_id=user_id,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
            session_id=None,
            session_title="Self-FK order",
        )
    )

    assert [message.id for message in response.saved_messages] == [source_id, dependent_id]
    session_id = response.session.id
    async with uow:
        persisted = await uow.chat_message_by_id_query.get_message_in_session(session_id, dependent_id)
    assert persisted is not None
    assert persisted.parent_chat_message_id == source_id
    assert persisted.continuation_source_message_id == source_id
    assert persisted.edited_source_message_id == source_id


@pytest.mark.asyncio
async def test_save_messages_with_existing_ids(
    db_session: AsyncSession,
    db_user: User,
    local_storage: FakeMediaStorage,
) -> None:
    """Test saving messages with pre-existing IDs through the use case.

    This scenario tests the deduplication logic in _persist_single_message
    which checks for existing message IDs before saving.
    """

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    use_case = SaveChatMessagesUseCase(unit_of_work=uow, storage=local_storage, media_settings=MediaSettings())

    user_id = db_user.id
    assert user_id is not None
    # First, save some messages
    msg1_id = uuid.uuid4()
    msg2_id = uuid.uuid4()

    _init2 = make_text_message(MessageRole.ASSISTANT, "Initial message 2", message_id=msg2_id)
    _init2.created_at = datetime.now(UTC)
    _init2.generation_request = GenerationRequestSnapshot(model="gpt-4")
    _init2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=20))
    initial_messages = [
        make_text_message(MessageRole.USER, "Initial message 1", message_id=msg1_id),
        _init2,
    ]
    initial_messages[0].created_at = datetime.now(UTC)

    initial_request = SaveChatMessagesUseCaseRequest(
        messages=initial_messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=None,
        session_title="Test Session",
    )
    initial_response = await use_case.execute(initial_request)
    session_id = initial_response.session.id
    assert session_id is not None
    assert len(initial_response.saved_messages) == 2

    # Now try to save messages again with the same IDs plus a new one
    msg3_id = uuid.uuid4()
    _dup3 = make_text_message(MessageRole.USER, "New message 3", message_id=msg3_id)
    _dup3.created_at = datetime.now(UTC)
    duplicate_messages = [
        initial_response.saved_messages[0].model_copy(update={"session_id": None, "user_id": None}),
        initial_response.saved_messages[1].model_copy(update={"session_id": None, "user_id": None}),
        _dup3,
    ]

    duplicate_request = SaveChatMessagesUseCaseRequest(
        messages=duplicate_messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=initial_response.session.revision,
        session_title=None,
    )

    # This should handle duplicates properly without causing refresh errors
    duplicate_response = await use_case.execute(duplicate_request)

    assert len(duplicate_response.saved_messages) == 3
    assert duplicate_response.saved_messages[0].id == msg1_id
    assert duplicate_response.saved_messages[1].id == msg2_id
    assert duplicate_response.saved_messages[2].id == msg3_id

    # Verify total messages in database via UoW
    async with uow:
        all_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=10, order="asc")
    assert len(all_messages) == 3  # Should only have 3 messages, not 5

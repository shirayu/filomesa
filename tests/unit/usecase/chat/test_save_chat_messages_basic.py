"""Tests for save chat messages use case - basic operations."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.save_chat_messages import (
    SaveChatMessagesUseCase,
    SaveChatMessagesUseCaseRequest,
    SaveChatMessagesUseCaseResponse,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.fixture
def use_case(uow: StubUnitOfWork) -> SaveChatMessagesUseCase:
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface

    mock_storage = AsyncMock(spec=MediaStorageInterface)
    return SaveChatMessagesUseCase(unit_of_work=uow, storage=mock_storage, media_settings=MediaSettings())


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def session_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.fixture
def test_messages() -> list[ChatMessage]:
    from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage

    m1 = make_text_message(MessageRole.USER, "Hello")
    m2 = make_text_message(MessageRole.ASSISTANT, "Hi there!")
    m2.generation_request = GenerationRequestSnapshot(model="gpt-3.5-turbo")
    m2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=10))
    return [m1, m2]


@pytest.mark.asyncio
async def test_save_messages_to_new_session(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    test_messages: list[ChatMessage],
) -> None:
    request = SaveChatMessagesUseCaseRequest(
        messages=test_messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=None,
        session_title=None,
    )
    response: SaveChatMessagesUseCaseResponse = await use_case.execute(request)

    assert response.session.id is not None
    assert response.session.user_id == user_id
    assert len(response.saved_messages) == len(test_messages)
    assert response.evidence.mutation_id == PersistedMutationId.CREATE_SESSION
    assert response.evidence.caller_kind == PersistedMutationCallerKind.CHAT_SESSION_SAVE_API
    assert response.evidence.persisted_step_kind == PersistedMutationStepKind.SESSION_CREATE
    assert response.evidence.source == PersistedMutationRevisionBatonSource.CREATED_SESSION
    assert response.evidence.replayed is False
    assert uow._committed is True
    chat_session_command = uow.chat_session_command
    chat_session_command.initialize_session_runtime_selection_calls.assert_called_once_with(
        response.session.id,
        response.saved_messages[-1].id,
    )

    saved_session = await uow.chat_session_query.get_session_by_id(response.session.id)
    assert saved_session is not None
    assert saved_session.user_id == user_id


@pytest.mark.asyncio
async def test_save_messages_to_existing_session(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    test_messages: list[ChatMessage],
) -> None:
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    request = SaveChatMessagesUseCaseRequest(
        messages=test_messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        session_title=None,
        expected_revision=1,
    )
    response: SaveChatMessagesUseCaseResponse = await use_case.execute(request)

    assert response.session.id == session_id
    assert len(response.saved_messages) == len(test_messages)
    assert uow._committed is True

    messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert len(messages) == len(test_messages)
    assert response.evidence.mutation_id == PersistedMutationId.SAVE_MESSAGES
    assert response.evidence.persisted_step_kind == PersistedMutationStepKind.MESSAGE_SAVE
    assert response.evidence.source == PersistedMutationRevisionBatonSource.UPDATED_SESSION
    assert response.evidence.replayed is False
    chat_session_command = uow.chat_session_command
    chat_session_command.settle_session_runtime_leaf_calls.assert_called_once_with(
        session_id,
        1,
        response.session.revision,
        response.saved_messages[-1].id,
    )


@pytest.mark.asyncio
async def test_save_existing_messages_retry_does_not_bump_revision(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    test_messages: list[ChatMessage],
) -> None:
    session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )
    persisted_messages = [
        message.model_copy(update={"session_id": session_id, "user_id": user_id}) for message in test_messages
    ]
    for message in persisted_messages:
        await uow.chat_message_command.add_session_message(session_id, message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))

    response = await use_case.execute(
        SaveChatMessagesUseCaseRequest(
            messages=persisted_messages,
            user_id=user_id,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
            session_id=session_id,
            session_title=None,
            expected_revision=1,
        )
    )

    assert response.session.revision == 2
    assert response.saved_messages == persisted_messages
    assert response.evidence.mutation_id == PersistedMutationId.SAVE_MESSAGES
    assert response.evidence.replayed is True


@pytest.mark.asyncio
@pytest.mark.parametrize("current_revision", [1, 2])
async def test_save_existing_messages_retry_allows_only_single_step_revision_window(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    test_messages: list[ChatMessage],
    current_revision: int,
) -> None:
    session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )
    persisted_messages = [
        message.model_copy(update={"session_id": session_id, "user_id": user_id}) for message in test_messages
    ]
    for message in persisted_messages:
        await uow.chat_message_command.add_session_message(session_id, message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": current_revision}))

    response = await use_case.execute(
        SaveChatMessagesUseCaseRequest(
            messages=persisted_messages,
            user_id=user_id,
            caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
            session_id=session_id,
            session_title=None,
            expected_revision=1,
        )
    )

    assert response.session.revision == current_revision
    assert response.saved_messages == persisted_messages


@pytest.mark.asyncio
async def test_save_existing_messages_retry_rejects_later_revision_window(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    test_messages: list[ChatMessage],
) -> None:
    session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )
    persisted_messages = [
        message.model_copy(update={"session_id": session_id, "user_id": user_id}) for message in test_messages
    ]
    for message in persisted_messages:
        await uow.chat_message_command.add_session_message(session_id, message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 3}))

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=persisted_messages,
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=session_id,
                session_title=None,
                expected_revision=1,
            )
        )

    assert exc_info.value.error_code == ChatErrorCode.SESSION_REVISION_CONFLICT


@pytest.mark.asyncio
async def test_save_existing_message_id_with_different_payload_is_not_noop(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )
    message_id = uuid.uuid4()
    existing_message = make_text_message(
        MessageRole.USER,
        "original",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    await uow.chat_message_command.add_session_message(session_id, existing_message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))
    changed_message = make_text_message(MessageRole.USER, "changed", message_id=message_id)

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=[changed_message],
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=session_id,
                session_title=None,
                expected_revision=1,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_save_existing_message_id_with_different_parent_is_not_noop(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )
    message_id = uuid.uuid4()
    original_parent_id = uuid.uuid4()
    changed_parent_id = uuid.uuid4()
    existing_message = make_text_message(
        MessageRole.USER,
        "same text",
        message_id=message_id,
        session_id=session_id,
        user_id=user_id,
    )
    existing_message.parent_chat_message_id = original_parent_id
    await uow.chat_message_command.add_session_message(session_id, existing_message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))
    changed_message = make_text_message(MessageRole.USER, "same text", message_id=message_id)
    changed_message.parent_chat_message_id = changed_parent_id

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=[changed_message],
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=session_id,
                session_title=None,
                expected_revision=1,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_save_existing_title_only_change_is_not_silent_noop(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    test_messages: list[ChatMessage],
) -> None:
    session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Original title",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )
    persisted_messages = [
        message.model_copy(update={"session_id": session_id, "user_id": user_id}) for message in test_messages
    ]
    for message in persisted_messages:
        await uow.chat_message_command.add_session_message(session_id, message)
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=persisted_messages,
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=session_id,
                session_title="Changed title",
                expected_revision=1,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_save_existing_empty_messages_is_not_noop_success(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=[],
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=session_id,
                session_title=None,
                expected_revision=1,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_existing_empty_messages_with_stale_revision_is_not_noop_success(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    session = await uow.chat_session_command.create_session(
        ChatSession(
            id=session_id,
            user_id=user_id,
            title="Test Session",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
            metadata=None,
        )
    )
    await uow.chat_session_command.update_session(session.model_copy(update={"revision": 2}))

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(
            SaveChatMessagesUseCaseRequest(
                messages=[],
                user_id=user_id,
                caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
                session_id=session_id,
                session_title=None,
                expected_revision=1,
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_rejects_missing_existing_session(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    test_messages: list[ChatMessage],
) -> None:
    """Existing-session save must not fall back to creating a new session."""
    request = SaveChatMessagesUseCaseRequest(
        messages=test_messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        session_title="New Session",
    )
    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND
    assert uow._committed is False

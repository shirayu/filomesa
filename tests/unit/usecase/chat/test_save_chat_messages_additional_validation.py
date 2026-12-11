"""Additional validation tests for SaveChatMessagesUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.save_chat_messages import (
    SaveChatMessagesUseCase,
    SaveChatMessagesUseCaseRequest,
)
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.fixture
def uow() -> StubUnitOfWork:
    """Create a stub unit of work for chat message tests."""
    return StubUnitOfWork()


@pytest.fixture
def use_case(uow: StubUnitOfWork) -> SaveChatMessagesUseCase:
    """Instantiate the use case with stub dependencies."""
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface

    mock_storage = AsyncMock(spec=MediaStorageInterface)
    return SaveChatMessagesUseCase(unit_of_work=uow, storage=mock_storage, media_settings=MediaSettings())


@pytest.fixture
def user_id() -> uuid.UUID:
    """Sample user identifier."""
    return uuid.uuid4()


@pytest.fixture
def session_id() -> uuid.UUID:
    """Sample session identifier."""
    return uuid.uuid4()


@pytest.mark.asyncio
async def test_save_messages_existing_messages_only_skip_validation(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """All persisted messages should bypass additional relationship validation."""
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Existing Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    message_id = uuid.uuid4()
    existing_message = make_text_message(
        MessageRole.USER, "Persisted", message_id=message_id, session_id=session_id, user_id=user_id
    )
    existing_message.created_at = datetime.now(UTC)
    await uow.chat_message_command.add_session_message(session_id, existing_message)

    request = SaveChatMessagesUseCaseRequest(
        messages=[existing_message.model_copy(update={"session_id": None, "user_id": None, "created_at": None})],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    response = await use_case.execute(request)

    assert len(response.saved_messages) == 1
    assert response.session.id == session_id
    assert uow._committed is True


@pytest.mark.asyncio
async def test_save_messages_duplicate_ids_in_payload_raises_error(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Duplicate message identifiers in the same payload should be rejected."""
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Duplicate Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    duplicate_id = uuid.uuid4()
    messages = [
        make_text_message(MessageRole.USER, "First copy", message_id=duplicate_id),
        make_text_message(MessageRole.ASSISTANT, "Second copy", message_id=duplicate_id),
    ]

    request = SaveChatMessagesUseCaseRequest(
        messages=messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.INVALID_PARENT_RELATIONSHIP
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_invalid_parent_identifier(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Non-UUID parent identifiers should raise INVALID_PARENT_RELATIONSHIP."""
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Invalid Parent",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    invalid_message = ChatMessage.model_construct(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[],
        text_content="Broken parent",
        parent_chat_message_id="not-a-uuid",
    )

    request = SaveChatMessagesUseCaseRequest(
        messages=[invalid_message],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.INVALID_PARENT_RELATIONSHIP
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_missing_generated_identifier_raises_error(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """If identifier generation fails, the use case should raise a validation error."""

    def fake_generate_message_id() -> object:
        return None

    monkeypatch.setattr(
        "filomesa.usecase.chat.save_chat_messages.generate_message_id",
        fake_generate_message_id,
    )

    request = SaveChatMessagesUseCaseRequest(
        messages=[make_text_message(MessageRole.USER, "broken", message_id=None)],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=None,
        session_title="Broken Session",
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.INVALID_PARENT_RELATIONSHIP
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_identifier_loss_during_validation(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Messages that lose identifiers mid-validation should be rejected."""
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Flaky Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    import filomesa.usecase.common.chat as common_chat

    original_build_id_map = common_chat._build_id_map

    def flaky_build_id_map(
        messages: list[ChatMessage],
    ) -> dict[uuid.UUID, ChatMessage]:
        id_map = original_build_id_map(messages)
        for message in messages:
            message.id = None
        return id_map

    monkeypatch.setattr(common_chat, "_build_id_map", flaky_build_id_map)

    parent_id = uuid.uuid4()
    child_id = uuid.uuid4()
    parent_msg = make_text_message(MessageRole.USER, "parent", message_id=parent_id)
    child_msg = make_text_message(MessageRole.ASSISTANT, "child", message_id=child_id)
    child_msg.parent_chat_message_id = parent_id
    messages = [parent_msg, child_msg]

    request = SaveChatMessagesUseCaseRequest(
        messages=messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.INVALID_PARENT_RELATIONSHIP
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_valid_nested_hierarchy_updates_session(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """A valid parent-child hierarchy should be stored without triggering cycle detection."""
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Valid hierarchy",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    first_id = uuid.uuid4()
    second_id = uuid.uuid4()
    third_id = uuid.uuid4()

    messages = [
        make_text_message(MessageRole.USER, "root", message_id=first_id),
        make_text_message(MessageRole.ASSISTANT, "child", message_id=second_id),
        make_text_message(MessageRole.USER, "grandchild", message_id=third_id),
    ]

    request = SaveChatMessagesUseCaseRequest(
        messages=messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    response = await use_case.execute(request)

    assert len(response.saved_messages) == 3
    assert response.session.id == session_id
    assert uow._committed is True


@pytest.mark.asyncio
async def test_save_messages_resolves_parent_reference_to_existing_batch_message(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """A new message's parent may resolve to an already-persisted message sent in the same batch.

    `_separate_messages` splits `existing_message_pairs` out of the new-message set before
    `validate_parent_relationships` runs, so the existing message's id would not appear in the
    new messages' id_map. This is the legitimate "existing session append" pattern:
    `validate_parent_relationships` must still resolve it via `resolvable_external_ids`.
    """
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Existing Session Append",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    existing_parent_id = uuid.uuid4()
    existing_parent_msg = make_text_message(
        MessageRole.USER, "previous", message_id=existing_parent_id, session_id=session_id, user_id=user_id
    )
    existing_parent_msg.created_at = datetime.now(UTC)
    await uow.chat_message_command.add_session_message(session_id, existing_parent_msg)

    child_id = uuid.uuid4()
    child_msg = make_text_message(MessageRole.ASSISTANT, "reply", message_id=child_id)
    child_msg.parent_chat_message_id = existing_parent_id

    request = SaveChatMessagesUseCaseRequest(
        messages=[
            existing_parent_msg.model_copy(update={"session_id": None, "user_id": None, "created_at": None}),
            child_msg,
        ],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    response = await use_case.execute(request)

    assert len(response.saved_messages) == 2
    assert any(
        msg.id == child_id and msg.parent_chat_message_id == existing_parent_id for msg in response.saved_messages
    )
    assert uow._committed is True


@pytest.mark.asyncio
async def test_save_messages_rejects_parent_reference_resolving_nowhere(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """A parent reference that matches no new message and no batch-sent existing message is rejected."""
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Dangling Parent",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    dangling_parent_id = uuid.uuid4()
    child_id = uuid.uuid4()
    child_msg = make_text_message(MessageRole.ASSISTANT, "reply", message_id=child_id)
    child_msg.parent_chat_message_id = dangling_parent_id
    request = SaveChatMessagesUseCaseRequest(
        messages=[child_msg],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.INVALID_PARENT_RELATIONSHIP
    assert uow._committed is False

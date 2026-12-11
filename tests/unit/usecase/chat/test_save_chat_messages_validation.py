"""Tests for save chat messages use case - validation and error handling."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, TextAttachmentPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.save_chat_messages import (
    SaveChatMessagesUseCase,
    SaveChatMessagesUseCaseRequest,
)
from filomesa.usecase.common.chat import _build_adjacency, _ensure_no_cycles
from filomesa.usecase.common.persisted_mutation_policy import PersistedMutationCallerKind
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.fixture
def uow() -> StubUnitOfWork:
    """Create stub unit of work."""
    return StubUnitOfWork()


@pytest.fixture
def use_case(uow: StubUnitOfWork) -> SaveChatMessagesUseCase:
    """Create use case with stub dependencies."""
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface

    mock_storage = AsyncMock(spec=MediaStorageInterface)
    return SaveChatMessagesUseCase(unit_of_work=uow, storage=mock_storage, media_settings=MediaSettings())


@pytest.fixture
def user_id() -> uuid.UUID:
    """Create a test user ID."""
    return uuid.uuid4()


@pytest.fixture
def other_user_id() -> uuid.UUID:
    """Create another test user ID."""
    return uuid.uuid4()


@pytest.fixture
def session_id() -> uuid.UUID:
    """Create a test session ID."""
    return uuid.uuid4()


@pytest.fixture
def test_messages() -> list[ChatMessage]:
    """Create test chat messages."""
    from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage

    m1 = make_text_message(MessageRole.USER, "Hello")
    m2 = make_text_message(MessageRole.ASSISTANT, "Hi there!")
    m2.generation_request = GenerationRequestSnapshot(model="gpt-3.5-turbo")
    m2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=10))
    return [m1, m2]


@pytest.mark.asyncio
async def test_save_messages_to_other_users_session_raises_error(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    other_user_id: uuid.UUID,
    session_id: uuid.UUID,
    test_messages: list[ChatMessage],
) -> None:
    """Test that saving to another user's session raises access denied error."""
    # Arrange - create session for other user
    existing_session = ChatSession(
        id=session_id,
        user_id=other_user_id,  # Session belongs to different user
        title="Other User's Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    # Act & Assert
    request = SaveChatMessagesUseCaseRequest(
        messages=test_messages,
        user_id=user_id,  # Different user trying to save
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND
    assert "permission" not in str(exc_info.value).lower()
    # Verify UnitOfWork commit was NOT called on error
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_skips_duplicate_by_id(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Test that messages with existing IDs are skipped (not saved again)."""
    # Arrange - create session
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    # Create messages with IDs
    msg1_id = uuid.uuid4()
    msg2_id = uuid.uuid4()
    msg3_id = uuid.uuid4()

    # Message 1 and 2 already exist in database
    from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage

    existing_msg1 = make_text_message(
        MessageRole.USER, "Hello", message_id=msg1_id, session_id=session_id, user_id=user_id
    )
    existing_msg1.created_at = datetime.now(UTC)
    existing_msg2 = make_text_message(
        MessageRole.ASSISTANT, "Hi there!", message_id=msg2_id, session_id=session_id, user_id=user_id
    )
    existing_msg2.generation_request = GenerationRequestSnapshot(model="gpt-3.5-turbo")
    existing_msg2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=10))
    existing_msg2.created_at = datetime.now(UTC)

    # Add existing messages to repository
    await uow.chat_message_command.add_session_message(session_id, existing_msg1)
    await uow.chat_message_command.add_session_message(session_id, existing_msg2)

    # Messages to save (including same-payload retries)
    dup1 = existing_msg1.model_copy(update={"session_id": None, "user_id": None, "created_at": None})
    dup2 = existing_msg2.model_copy(update={"session_id": None, "user_id": None, "created_at": None})
    new3 = make_text_message(MessageRole.USER, "How are you?", message_id=msg3_id)
    messages = [dup1, dup2, new3]

    # Act
    request = SaveChatMessagesUseCaseRequest(
        messages=messages,
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )
    response = await use_case.execute(request)

    # Assert
    assert response.session.id == session_id
    assert len(response.saved_messages) == 3  # All 3 messages in response
    # Verify UnitOfWork commit was called
    assert uow._committed is True

    # Verify total messages in repository (2 existing + 1 new)
    all_messages = await uow.chat_message_query.list_session_messages(session_id, offset=0, limit=None, order="asc")
    assert len(all_messages) == 3


@pytest.mark.asyncio
async def test_save_messages_rejects_id_from_other_session(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    """Ensure importing messages cannot reuse IDs from another session."""
    other_user_id = uuid.uuid4()
    other_session_id = uuid.uuid4()
    existing_session = ChatSession(
        id=other_session_id,
        user_id=other_user_id,
        title="Existing Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    existing_message_id = uuid.uuid4()
    existing_message = make_text_message(
        MessageRole.USER, "Original", message_id=existing_message_id, session_id=other_session_id, user_id=other_user_id
    )
    existing_message.created_at = datetime.now(UTC)
    await uow.chat_message_command.add_session_message(other_session_id, existing_message)

    request = SaveChatMessagesUseCaseRequest(
        messages=[make_text_message(MessageRole.USER, "Should not be reused", message_id=existing_message_id)],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=None,
        session_title="Imported Chat",
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_self_parent_raises_error(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Ensure a message referencing itself as parent raises an error."""
    # Arrange - create session
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Self parent session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    message_id = uuid.uuid4()
    loop_msg = make_text_message(MessageRole.USER, "Loop", message_id=message_id)
    loop_msg.parent_chat_message_id = message_id
    messages = [loop_msg]

    # Act & Assert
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

    assert exc_info.value.error_code == ChatErrorCode.CIRCULAR_REFERENCE_DETECTED
    # Verify no commit on error
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_circular_reference_raises_error(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Ensure circular parent relationships are rejected."""
    # Arrange - create session
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Circular session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    parent_id = uuid.uuid4()
    child_id = uuid.uuid4()

    p_msg = make_text_message(MessageRole.USER, "Parent", message_id=parent_id)
    p_msg.parent_chat_message_id = child_id
    c_msg = make_text_message(MessageRole.ASSISTANT, "Child", message_id=child_id)
    c_msg.parent_chat_message_id = parent_id
    messages = [p_msg, c_msg]

    # Act & Assert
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

    assert exc_info.value.error_code == ChatErrorCode.CIRCULAR_REFERENCE_DETECTED
    # Verify no commit on error
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_requires_message_id_when_parent_refers_to_batch_message() -> None:
    """Defensive validation should reject missing child ids when a parent is in the batch map."""
    parent_id = uuid.uuid4()
    child_msg = make_text_message(MessageRole.ASSISTANT, "child", message_id=None)
    child_msg.parent_chat_message_id = parent_id
    messages = [child_msg]
    id_map = {
        parent_id: make_text_message(MessageRole.USER, "parent", message_id=parent_id),
    }

    with pytest.raises(AppException) as exc_info:
        _build_adjacency(messages, id_map, resolvable_external_ids=frozenset())

    assert exc_info.value.error_code == ChatErrorCode.INVALID_PARENT_RELATIONSHIP


@pytest.mark.asyncio
async def test_save_messages_rejects_text_attachment_exceeding_total_limit(
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Ensure SaveChatMessagesUseCase enforces MediaSettings.text_attachment_* limits."""
    from unittest.mock import AsyncMock

    from filomesa.domain.services.media_storage import MediaStorageInterface

    mock_storage = AsyncMock(spec=MediaStorageInterface)
    strict_settings = MediaSettings(message_text_max_bytes=5)
    use_case = SaveChatMessagesUseCase(unit_of_work=uow, storage=mock_storage, media_settings=strict_settings)

    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Attachment session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    message = make_text_message(MessageRole.USER, "Hello")
    message.parts = [
        *message.parts,
        TextAttachmentPart(type=ContentPartType.TEXT_ATTACHMENT, filename="notes.txt", text="way more than 5 bytes"),
    ]

    request = SaveChatMessagesUseCaseRequest(
        messages=[message],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=1,
        session_title=None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ValidationErrorCode.TEXT_CONTENT_TOO_LARGE
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_new_session_rejects_expected_revision(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    """expected_revision only makes sense once a session already has a revision to match."""
    request = SaveChatMessagesUseCaseRequest(
        messages=[make_text_message(MessageRole.USER, "Hello")],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=None,
        expected_revision=1,
        session_title="New session",
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    assert uow._committed is False


@pytest.mark.asyncio
async def test_save_messages_existing_session_requires_expected_revision(
    use_case: SaveChatMessagesUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
) -> None:
    """Mutating an existing session without an expected_revision cannot detect conflicts."""
    existing_session = ChatSession(
        id=session_id,
        user_id=user_id,
        title="Existing session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
        metadata=None,
    )
    await uow.chat_session_command.create_session(existing_session)

    request = SaveChatMessagesUseCaseRequest(
        messages=[make_text_message(MessageRole.USER, "Hello")],
        user_id=user_id,
        caller_kind=PersistedMutationCallerKind.CHAT_SESSION_SAVE_API,
        session_id=session_id,
        expected_revision=None,
        session_title=None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED
    assert uow._committed is False


def test_ensure_no_cycles_shared_subtree_visits_node_once() -> None:  # lint: allow-no-assert - acyclic no-raise
    """DFS visited set: a node reachable from multiple roots is traversed only once.

    Diamond shape: root_a -> shared, root_b -> shared
    The second traversal of 'shared' must hit the `if node_id in visited: return` branch.
    """
    shared_id = uuid.uuid4()
    root_a = uuid.uuid4()
    root_b = uuid.uuid4()
    # adjacency: root_a and root_b both point to shared (diamond / shared subtree)
    adjacency: dict[uuid.UUID, list[uuid.UUID]] = {
        root_a: [shared_id],
        root_b: [shared_id],
        shared_id: [],
    }
    # Must not raise; visited set prevents redundant re-traversal
    _ensure_no_cycles(adjacency)

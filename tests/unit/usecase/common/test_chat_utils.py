"""Tests for chat use case helper utilities."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, TextAttachmentPart, TextPart
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.common.chat import (
    get_session_for_user,
    save_prepared_messages,
    validate_parent_relationships,
    validate_text_attachment_limits,
)
from tests.unit.stubs.chat_session_repositories import StubChatSessionQueryRepository
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _make_message_with_attachments(*attachments: TextAttachmentPart) -> ChatMessage:
    return ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello"), *attachments],
    )


def _make_attachment(filename: str, text: str) -> TextAttachmentPart:
    return TextAttachmentPart(type=ContentPartType.TEXT_ATTACHMENT, filename=filename, text=text)


def _make_message(
    message_id: uuid.UUID,
    *,
    parent_chat_message_id: uuid.UUID | None = None,
    continuation_source_message_id: uuid.UUID | None = None,
    edited_source_message_id: uuid.UUID | None = None,
) -> ChatMessage:
    return ChatMessage(
        id=message_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text=str(message_id))],
        parent_chat_message_id=parent_chat_message_id,
        continuation_source_message_id=continuation_source_message_id,
        edited_source_message_id=edited_source_message_id,
    )


@pytest.fixture
def session_id() -> SessionId:
    """Provide a deterministic session identifier for tests."""
    return uuid.uuid4()


@pytest.fixture
def user_id() -> UserId:
    """Provide a deterministic user identifier for tests."""
    return uuid.uuid4()


@pytest.fixture
def chat_repository() -> StubChatSessionQueryRepository:
    """Stub chat repository adhering to the interface."""
    return StubChatSessionQueryRepository()


@pytest.fixture
def chat_session(session_id: SessionId, user_id: UserId) -> ChatSession:
    """Construct a sample chat session owned by the provided user."""
    return ChatSession(
        id=session_id,
        user_id=user_id,
        title="Sample",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )


def test_validate_parent_relationships_accepts_empty_message_batch() -> None:  # lint: allow-no-assert - empty no-raise
    """Empty save batches have no parent graph to validate."""
    validate_parent_relationships([])


def test_validate_parent_relationships_rejects_parent_resolving_nowhere() -> None:
    """A parent id absent from both the batch and resolvable_external_ids is rejected."""
    child = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello")],
        parent_chat_message_id=uuid.uuid4(),
    )

    with pytest.raises(AppException) as exc_info:
        validate_parent_relationships([child])

    assert exc_info.value.error_code == ChatErrorCode.INVALID_PARENT_RELATIONSHIP


def test_validate_parent_relationships_accepts_parent_in_resolvable_external_ids() -> None:
    """A parent id outside the batch but present in resolvable_external_ids is accepted."""
    external_parent_id = uuid.uuid4()
    child = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello")],
        parent_chat_message_id=external_parent_id,
    )

    result = validate_parent_relationships([child], resolvable_external_ids=frozenset({external_parent_id}))

    assert result is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "reference_field",
    ["parent_chat_message_id", "continuation_source_message_id", "edited_source_message_id"],
)
async def test_save_prepared_messages_persists_each_self_fk_source_before_dependent(
    reference_field: str,
) -> None:
    """All chat_messages self-FKs must be inserted after their batch-local source."""
    source_id = uuid.UUID(int=1)
    dependent_id = uuid.UUID(int=2)
    dependent = _make_message(dependent_id)
    dependent = dependent.model_copy(update={reference_field: source_id})
    messages = [dependent, _make_message(source_id)]
    uow = StubUnitOfWork()

    persisted = await save_prepared_messages(uow, uuid.UUID(int=3), messages)

    assert [message.id for message in persisted] == [source_id, dependent_id]
    assert [call[0][1].id for call in uow.chat_message_command.add_session_message_calls.calls] == [
        source_id,
        dependent_id,
    ]


@pytest.mark.asyncio
async def test_save_prepared_messages_uses_stable_kahn_order_for_branches() -> None:
    """Newly-ready messages rejoin the ready queue using their original input index."""
    root_a_id = uuid.UUID(int=1)
    child_a_id = uuid.UUID(int=2)
    root_b_id = uuid.UUID(int=3)
    child_b_id = uuid.UUID(int=4)
    grandchild_id = uuid.UUID(int=5)
    independent_id = uuid.UUID(int=6)
    messages = [
        _make_message(child_a_id, parent_chat_message_id=root_a_id),
        _make_message(root_a_id),
        _make_message(child_b_id, parent_chat_message_id=root_b_id),
        _make_message(root_b_id),
        _make_message(grandchild_id, continuation_source_message_id=child_a_id),
        _make_message(independent_id),
    ]
    uow = StubUnitOfWork()

    persisted = await save_prepared_messages(uow, uuid.UUID(int=7), messages)

    expected_ids = [root_a_id, child_a_id, root_b_id, child_b_id, grandchild_id, independent_id]
    assert [message.id for message in persisted] == expected_ids
    assert [call[0][1].id for call in uow.chat_message_command.add_session_message_calls.calls] == expected_ids


@pytest.mark.asyncio
async def test_save_prepared_messages_rejects_cycle_before_first_insert() -> None:
    """Cycle detection happens before the command repository receives any message."""
    first_id = uuid.UUID(int=8)
    second_id = uuid.UUID(int=9)
    messages = [
        _make_message(first_id, parent_chat_message_id=second_id),
        _make_message(second_id, continuation_source_message_id=first_id),
    ]
    uow = StubUnitOfWork()

    with pytest.raises(AppException) as exc_info:
        await save_prepared_messages(uow, uuid.UUID(int=10), messages)

    assert exc_info.value.error_code == ChatErrorCode.CIRCULAR_REFERENCE_DETECTED
    uow.chat_message_command.add_session_message_calls.assert_not_called()


@pytest.mark.parametrize(
    "reference_field",
    ["parent_chat_message_id", "continuation_source_message_id", "edited_source_message_id"],
)
def test_validate_parent_relationships_rejects_cycles_across_each_self_fk(reference_field: str) -> None:
    """A cycle through any self-FK is rejected before persistence can start."""
    first_id = uuid.UUID(int=11)
    second_id = uuid.UUID(int=12)
    messages = [
        _make_message(first_id).model_copy(update={reference_field: second_id}),
        _make_message(second_id).model_copy(update={reference_field: first_id}),
    ]

    with pytest.raises(AppException) as exc_info:
        validate_parent_relationships(messages)

    assert exc_info.value.error_code == ChatErrorCode.CIRCULAR_REFERENCE_DETECTED


def test_validate_parent_relationships_rejects_cycle_across_self_fk_columns() -> None:
    """References in different self-FK columns share one cycle boundary."""
    first_id = uuid.UUID(int=13)
    second_id = uuid.UUID(int=14)
    messages = [
        _make_message(first_id, parent_chat_message_id=second_id),
        _make_message(second_id, edited_source_message_id=first_id),
    ]

    with pytest.raises(AppException) as exc_info:
        validate_parent_relationships(messages)

    assert exc_info.value.error_code == ChatErrorCode.CIRCULAR_REFERENCE_DETECTED


@pytest.mark.asyncio
async def test_get_session_for_user_combines_fetch_and_access(
    chat_repository: StubChatSessionQueryRepository,
    chat_session: ChatSession,
    session_id: SessionId,
    user_id: UserId,
) -> None:
    """Ensure combined helper fetches and validates ownership."""
    chat_repository.add_session(chat_session)

    result = await get_session_for_user(chat_repository, session_id, user_id)

    assert result is chat_session


@pytest.mark.asyncio
async def test_get_session_for_user_other_owner_is_not_found(
    chat_repository: StubChatSessionQueryRepository,
    chat_session: ChatSession,
    session_id: SessionId,
) -> None:
    """A session owned by someone else is reported exactly like a missing one."""
    chat_repository.add_session(chat_session)
    other_user = uuid.uuid4()

    with pytest.raises(AppException) as exc_info:
        await get_session_for_user(chat_repository, session_id, other_user)

    assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND


class TestValidateTextAttachmentLimits:
    """Tests for validate_text_attachment_limits."""

    def test_no_attachments_is_a_no_op(self) -> None:  # lint: allow-no-assert - zero attachments no-raise
        message = _make_message_with_attachments()
        validate_text_attachment_limits(message, MediaSettings())

    def test_accepts_attachments_within_limits(self) -> None:  # lint: allow-no-assert - within limits no-raise
        message = _make_message_with_attachments(_make_attachment("a.txt", "hello"), _make_attachment("b.md", "world"))
        validate_text_attachment_limits(message, MediaSettings())

    def test_accepts_21_attachments_under_byte_limit(self) -> None:  # lint: allow-no-assert - no validation error
        message = _make_message_with_attachments(*(_make_attachment(f"{index}.txt", "x") for index in range(21)))

        validate_text_attachment_limits(message, MediaSettings())

    def test_rejects_body_text_over_message_limit(self) -> None:
        message = ChatMessage(
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="six bytes")],
        )
        settings = MediaSettings(message_text_max_bytes=5)

        with pytest.raises(AppException) as exc_info:
            validate_text_attachment_limits(message, settings)

        assert exc_info.value.error_code == ValidationErrorCode.TEXT_CONTENT_TOO_LARGE

    def test_rejects_body_and_attachments_over_combined_limit(self) -> None:
        message = _make_message_with_attachments(_make_attachment("a.txt", "12345"))
        settings = MediaSettings(message_text_max_bytes=9)

        with pytest.raises(AppException) as exc_info:
            validate_text_attachment_limits(message, settings)

        assert exc_info.value.error_code == ValidationErrorCode.TEXT_CONTENT_TOO_LARGE
        assert "10 bytes" in str(exc_info.value)

    def test_rejects_combined_attachments_exceeding_total_limit(self) -> None:
        message = _make_message_with_attachments(
            _make_attachment("a.txt", "1234567890"), _make_attachment("b.txt", "1234567890")
        )

        settings = MediaSettings(message_text_max_bytes=24)
        with pytest.raises(AppException) as exc_info:
            validate_text_attachment_limits(message, settings)

        assert exc_info.value.error_code == ValidationErrorCode.TEXT_CONTENT_TOO_LARGE

    def test_accepts_attachments_at_exact_limits(self) -> None:  # lint: allow-no-assert - exact limits inclusive
        message = _make_message_with_attachments(_make_attachment("a.txt", "12345"), _make_attachment("b.txt", "67890"))
        settings = MediaSettings(message_text_max_bytes=15)

        validate_text_attachment_limits(message, settings)

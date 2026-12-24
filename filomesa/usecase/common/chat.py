from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.chat_session_query import ChatSessionQueryRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import TextAttachmentPart, TextPart
from filomesa.domain.value_objects.generation_record import GenerationFailureSource
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, UserId
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.common.chat_message_ordering import build_adjacency as _build_adjacency
from filomesa.usecase.common.chat_message_ordering import build_id_map as _build_id_map
from filomesa.usecase.common.chat_message_ordering import ensure_no_cycles as _ensure_no_cycles
from filomesa.usecase.common.chat_message_ordering import (
    order_messages_for_persistence as _order_messages_for_persistence,
)


async def get_session_for_user(
    chat_session_query: ChatSessionQueryRepositoryInterface,
    session_id: SessionId,
    user_id: UserId,
    *,
    not_found_message: str | None = None,
) -> ChatSession:
    """Fetch an owner-scoped session; a session owned by someone else is indistinguishable from a missing one."""
    session = await chat_session_query.get_session_by_id_for_user(user_id, session_id)
    if session is None:
        raise AppException(
            ChatErrorCode.SESSION_NOT_FOUND,
            not_found_message or f"Chat session {session_id} not found",
        )
    return session


def validate_text_attachment_limits(message: ChatMessage, media_settings: MediaSettings) -> None:
    """Enforce admin-configurable inline text limits across the whole message.

    Pydantic schemas cannot access DB-backed settings, so this check runs in
    the usecase layer.
    """
    total_bytes = sum(
        len(part.text.encode("utf-8")) for part in message.parts if isinstance(part, (TextPart, TextAttachmentPart))
    )

    if total_bytes > media_settings.message_text_max_bytes:
        raise AppException(
            ValidationErrorCode.TEXT_CONTENT_TOO_LARGE,
            f"Message text size of {total_bytes} bytes exceeds the {media_settings.message_text_max_bytes} byte limit",
        )


def validate_parent_relationships(
    messages: list[ChatMessage],
    *,
    resolvable_external_ids: frozenset[MessageId] = frozenset(),
) -> None:
    """Validate parent-child relationships for a batch of messages.

    `resolvable_external_ids` are message ids that are known to exist (e.g. batch
    messages already persisted in the database, see `existing_message_pairs` in
    `SaveChatMessagesUseCase`) but are not part of `messages` itself, so a parent
    reference resolving there is legitimate rather than dangling.
    """
    if not messages:
        return

    id_map = _build_id_map(messages)
    adjacency = _build_adjacency(
        messages,
        id_map,
        resolvable_external_ids=resolvable_external_ids,
        validate_parent_ids=True,
    )

    if not adjacency:
        return

    _ensure_no_cycles(adjacency)


def message_not_found_error() -> AppException:
    """Uniform response for a message ID that is absent or outside the caller's session."""
    return AppException(ChatErrorCode.MESSAGE_NOT_FOUND, "Message not found")


async def get_existing_message_by_id(
    uow: UnitOfWorkInterface,
    message: ChatMessage,
    session_id: SessionId | None,
) -> ChatMessage | None:
    """Fetch a pre-existing message by ID; an ID owned elsewhere is reported as not found."""
    if message.id is None:
        return None
    return await get_existing_message_in_session(uow, message.id, session_id)


# lint-ignore: chat-usecase-owner-scope - client-supplied message ID collision lookup
async def get_existing_message_in_session(
    uow: UnitOfWorkInterface,
    message_id: MessageId,
    session_id: SessionId | None,
) -> ChatMessage | None:
    """Return the message with this ID when it lives in the session, None when the ID is unused.

    An ID used by any other session or user raises the same MESSAGE_NOT_FOUND response, so
    callers cannot tell where a colliding ID lives.
    """
    existing_message = None
    if session_id is not None:
        existing_message = await uow.chat_message_by_id_query.get_message_in_session(session_id, message_id)
    if existing_message is None:
        existing_message = await uow.chat_message_by_id_query.get_message_by_id(message_id)
    if existing_message is not None and (session_id is None or existing_message.session_id != session_id):
        raise message_not_found_error()
    return existing_message


async def save_prepared_messages(
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    prepared_messages: list[ChatMessage],
) -> list[ChatMessage]:
    """Persist messages taken from a caller's document in batch-local self-FK dependency order.

    A document is never proof that the server observed a failure, so its claimed source is replaced.
    """
    persisted_messages: list[ChatMessage] = []
    for prepared_message in _order_messages_for_persistence(prepared_messages):
        result = prepared_message.generation_result
        if result is not None:
            result = result.with_failure_source(GenerationFailureSource.CLIENT_REPORTED)
        persisted = await uow.chat_message_command.add_session_message(
            session_id, prepared_message.model_copy(update={"generation_result": result})
        )
        persisted_messages.append(persisted)
    return persisted_messages

"""Null-safe helpers connecting a streaming response generator to the stream registry."""

from __future__ import annotations

from filomesa.domain.services.chat_stream_registry import (
    ChatStreamRegistryInterface,
    ChatStreamStopResult,
    ChatStreamStopStatus,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision


def register_stream_for_stop(
    stream_registry: ChatStreamRegistryInterface | None,
    *,
    session_id: SessionId,
    assistant_message_id: MessageId,
) -> None:
    if stream_registry is not None:
        stream_registry.register(session_id=session_id, assistant_message_id=assistant_message_id)


def resolve_stream_naturally_completed(
    stream_registry: ChatStreamRegistryInterface | None,
    *,
    session_id: SessionId,
    assistant_message_id: MessageId,
) -> None:
    """Close out the registry entry for a stream that finished on its own.

    Must run on every natural-completion path (success or provider failure) so a
    concurrent stop request racing with completion does not wait forever; see
    ChatStreamRegistryInterface's "every registered stream must resolve" contract.
    """
    if stream_registry is not None:
        stream_registry.resolve_naturally_completed(session_id=session_id, assistant_message_id=assistant_message_id)


def resolve_stream_stop_persisted(
    stream_registry: ChatStreamRegistryInterface | None,
    *,
    session_id: SessionId,
    assistant_message_id: MessageId,
    session_revision: SessionRevision,
    persisted: bool,
) -> None:
    if stream_registry is None:
        return
    stream_registry.resolve_stopped(
        session_id=session_id,
        assistant_message_id=assistant_message_id,
        result=ChatStreamStopResult(
            session_id=session_id,
            assistant_message_id=assistant_message_id,
            status=ChatStreamStopStatus.STOPPED_PERSISTED,
            session_revision=session_revision,
            persisted=persisted,
        ),
    )


def resolve_stream_stop_failed(
    stream_registry: ChatStreamRegistryInterface | None,
    *,
    session_id: SessionId,
    assistant_message_id: MessageId,
    error: BaseException,
) -> None:
    if stream_registry is not None:
        stream_registry.resolve_failed(session_id=session_id, assistant_message_id=assistant_message_id, error=error)

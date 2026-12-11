"""Apply the Decision series policy to persisted graphs plus the messages a mutation adds."""

from __future__ import annotations

from collections.abc import Sequence

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.decision_series_policy import ensure_no_decision_content, validate_decision_series
from filomesa.domain.value_objects.identifiers import MessageId, SessionId


async def _persisted_graph(uow: UnitOfWorkInterface, session_id: SessionId) -> list[ChatMessage]:
    return await uow.chat_message_list.list_session_messages(session_id, 0, None, "asc")


def _with_additions(persisted: list[ChatMessage], additions: Sequence[ChatMessage]) -> list[ChatMessage]:
    persisted_message_ids: set[MessageId | None] = {message.id for message in persisted}
    return [*persisted, *(message for message in additions if message.id not in persisted_message_ids)]


async def ensure_decision_series_after(
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    additions: Sequence[ChatMessage],
    *,
    persisted: bool = True,
) -> None:
    """Validate the session's persisted graph, siblings included, together with the added messages.

    A session created in the same transaction has no persisted graph to read.
    """
    if not additions:
        return
    graph = await _persisted_graph(uow, session_id) if persisted else []
    validate_decision_series(_with_additions(graph, additions))


async def ensure_normal_chat_generation_allowed(
    uow: UnitOfWorkInterface,
    session_id: SessionId,
    additions: Sequence[ChatMessage] = (),
) -> None:
    """Reject normal chat generation when the session graph or the added messages hold Decision content."""
    ensure_no_decision_content(_with_additions(await _persisted_graph(uow, session_id), additions))

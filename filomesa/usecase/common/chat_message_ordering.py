"""Dependency validation and ordering for batches of chat messages."""

import heapq
from uuid import UUID

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import MessageId


def build_id_map(messages: list[ChatMessage]) -> dict[UUID, ChatMessage]:
    id_map: dict[UUID, ChatMessage] = {}
    for message in messages:
        if message.id is None:
            raise AppException(
                ChatErrorCode.INVALID_PARENT_RELATIONSHIP,
                "Messages must include identifiers before validation",
            )
        if message.id in id_map:
            raise AppException(
                ChatErrorCode.INVALID_PARENT_RELATIONSHIP,
                "Duplicate message identifiers detected in payload",
            )
        id_map[message.id] = message
    return id_map


def build_adjacency(
    messages: list[ChatMessage],
    id_map: dict[UUID, ChatMessage],
    *,
    resolvable_external_ids: frozenset[MessageId],
    validate_parent_ids: bool = True,
) -> dict[UUID, list[UUID]]:
    adjacency: dict[UUID, list[UUID]] = {}
    for message in messages:
        for reference_index, reference_id in enumerate(_self_fk_references(message)):
            _append_reference_edge(
                adjacency,
                message,
                reference_id,
                reference_index=reference_index,
                id_map=id_map,
                resolvable_external_ids=resolvable_external_ids,
                validate_parent_ids=validate_parent_ids,
            )
    return adjacency


def _self_fk_references(message: ChatMessage) -> tuple[MessageId | None, ...]:
    return (message.parent_chat_message_id, message.continuation_source_message_id, message.edited_source_message_id)


def _append_reference_edge(
    adjacency: dict[UUID, list[UUID]],
    message: ChatMessage,
    reference_id: MessageId | None,
    *,
    reference_index: int,
    id_map: dict[UUID, ChatMessage],
    resolvable_external_ids: frozenset[MessageId],
    validate_parent_ids: bool,
) -> None:
    if reference_id is None:
        return
    referenced_uuid = _parse_self_fk_reference(reference_id, is_parent=reference_index == 0)
    if reference_index == 0 and validate_parent_ids:
        _validate_parent_reference(referenced_uuid, id_map, resolvable_external_ids)
    if message.id is None:
        raise AppException(
            ChatErrorCode.INVALID_PARENT_RELATIONSHIP,
            "Messages must include identifiers before validation",
        )
    if referenced_uuid in id_map:
        adjacency.setdefault(referenced_uuid, []).append(message.id)


def _parse_self_fk_reference(reference_id: object, *, is_parent: bool) -> MessageId:
    try:
        return UUID(str(reference_id))
    except (ValueError, TypeError, AttributeError) as err:
        reference_name = "Parent message ID" if is_parent else "Source message ID"
        raise AppException(
            ChatErrorCode.INVALID_PARENT_RELATIONSHIP,
            f"{reference_name} must be a UUID value",
        ) from err


def _validate_parent_reference(
    parent_chat_message_id: MessageId,
    id_map: dict[UUID, ChatMessage],
    resolvable_external_ids: frozenset[MessageId],
) -> None:
    if parent_chat_message_id not in id_map and parent_chat_message_id not in resolvable_external_ids:
        raise AppException(
            ChatErrorCode.INVALID_PARENT_RELATIONSHIP,
            "Parent message ID does not resolve to any message in the batch or existing session",
        )


def ensure_no_cycles(adjacency: dict[UUID, list[UUID]]) -> None:
    visited: set[UUID] = set()
    stack: set[UUID] = set()

    # lint: primitive-type-exempt - transport boundary representation
    def dfs(node_id: UUID) -> None:
        if node_id in stack:
            raise AppException(
                ChatErrorCode.CIRCULAR_REFERENCE_DETECTED,
                "Circular parent reference detected in message batch",
            )
        if node_id in visited:
            return

        stack.add(node_id)
        for child_id in adjacency.get(node_id, []):
            dfs(child_id)
        stack.remove(node_id)
        visited.add(node_id)

    for root_id in adjacency:
        dfs(root_id)


def order_messages_for_persistence(messages: list[ChatMessage]) -> list[ChatMessage]:
    """Return messages in stable dependency order for immediate self-FK inserts."""
    if not messages:
        return []

    id_map = build_id_map(messages)
    adjacency = build_adjacency(
        messages,
        id_map,
        resolvable_external_ids=frozenset(),
        validate_parent_ids=False,
    )
    if not adjacency:
        return list(messages)

    input_indexes = {message_id: index for index, message_id in enumerate(id_map)}
    dependency_counts = dict.fromkeys(id_map, 0)
    for dependent_ids in adjacency.values():
        for dependent_id in dependent_ids:
            dependency_counts[dependent_id] += 1

    ready = [
        (input_indexes[message_id], message_id)
        for message_id, dependency_count in dependency_counts.items()
        if dependency_count == 0
    ]
    heapq.heapify(ready)

    ordered: list[ChatMessage] = []
    while ready:
        _, message_id = heapq.heappop(ready)
        ordered.append(id_map[message_id])
        for dependent_id in adjacency.get(message_id, []):
            dependency_counts[dependent_id] -= 1
            if dependency_counts[dependent_id] == 0:
                heapq.heappush(ready, (input_indexes[dependent_id], dependent_id))

    if len(ordered) != len(messages):
        ensure_no_cycles(adjacency)
        raise AppException(
            ChatErrorCode.CIRCULAR_REFERENCE_DETECTED,
            "Circular self-reference detected in message batch",
        )

    return ordered

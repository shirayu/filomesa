"""Runtime history graph topology validation."""

from typing import NoReturn

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    EmptyRuntimeSelectionKind,
    RuntimeSelectionKind,
    SelectedLeafRuntimeSelectionKind,
)
from filomesa.domain.value_objects.identifiers import MessageId
from filomesa.domain.value_objects.runtime_history_contract import (
    EmptySelection,
    SelectedLeaf,
)


def validated_runtime_selection(
    settlement: SessionSettlementRecord,
    messages: list[ChatMessage],
) -> EmptySelection | SelectedLeaf:
    messages_by_identity = _index_messages(messages)
    children = _index_children(messages)
    _validate_parent_topology(messages, messages_by_identity)

    if settlement.selection_kind == RuntimeSelectionKind.EMPTY:
        if messages or settlement.selected_message_id is not None:
            _contract_failure("Empty runtime selection has a non-empty graph")
        return EmptySelection(kind=EmptyRuntimeSelectionKind.EMPTY)

    if settlement.selection_kind != RuntimeSelectionKind.SELECTED_LEAF:
        _contract_failure("Settled runtime history has no selection")
    selected_message_identity = settlement.selected_message_id
    if (
        selected_message_identity is None
        or selected_message_identity not in messages_by_identity
        or children.get(selected_message_identity)
    ):
        _contract_failure("Selected runtime message is not a leaf")
    return SelectedLeaf(
        kind=SelectedLeafRuntimeSelectionKind.SELECTED_LEAF,
        message_id=selected_message_identity,
    )


def _index_messages(messages: list[ChatMessage]) -> dict[MessageId, ChatMessage]:
    result: dict[MessageId, ChatMessage] = {}
    for message in messages:
        if message.id is None or message.id in result:
            _contract_failure("Runtime history contains an invalid message identity")
        result[message.id] = message
    return result


def _index_children(messages: list[ChatMessage]) -> dict[MessageId, set[MessageId]]:
    children: dict[MessageId, set[MessageId]] = {}
    for message in messages:
        if message.id is not None and message.parent_chat_message_id is not None:
            children.setdefault(message.parent_chat_message_id, set()).add(message.id)
    return children


def _validate_parent_topology(
    messages: list[ChatMessage],
    messages_by_identity: dict[MessageId, ChatMessage],
) -> None:
    for message in messages:
        parent_message_identity = message.parent_chat_message_id
        if parent_message_identity is not None and parent_message_identity not in messages_by_identity:
            _contract_failure(
                "Runtime history contains a dangling parent",
                error_code=ChatErrorCode.INVALID_PARENT_RELATIONSHIP,
            )
        _assert_acyclic(message, messages_by_identity)


def _assert_acyclic(message: ChatMessage, messages_by_identity: dict[MessageId, ChatMessage]) -> None:
    seen: set[MessageId] = set()
    current = message
    while current.parent_chat_message_id is not None:
        parent_message_identity = current.parent_chat_message_id
        if parent_message_identity in seen or parent_message_identity == message.id:
            _contract_failure("Runtime history graph contains a cycle")
        seen.add(parent_message_identity)
        current = messages_by_identity[parent_message_identity]


def _contract_failure(message: str, *, error_code: ErrorCode = ServerErrorCode.INTERNAL_ERROR) -> NoReturn:
    raise AppException(error_code, message)

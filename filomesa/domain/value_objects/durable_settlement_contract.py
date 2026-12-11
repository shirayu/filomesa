"""Closed products for durable and normal settled graph decisions."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, TerminalSettlement
from filomesa.domain.value_objects.durable_runtime_contract import (
    RuntimeSelectionKind,
    SettlementEffect,
    TerminalSettlementInput,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionRevision, SettlementGeneration
from filomesa.domain.value_objects.json_types import JsonObject


class SettlementGraphMessage(BaseModel):
    """Canonical message topology and ordering input for a graph mutation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    message_id: MessageId
    parent_message_id: MessageId | None
    created_at: datetime


class SettledGraphSelection(BaseModel):
    """Valid runtime selection after one normal settled graph mutation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: RuntimeSelectionKind
    message_id: MessageId | None


def decide_settled_graph_selection(
    *,
    selection_kind: RuntimeSelectionKind,
    selected_message_id: MessageId | None,
    messages: tuple[SettlementGraphMessage, ...],
    removed_message_ids: frozenset[MessageId],
    explicit_successor_message_id: MessageId | None = None,
) -> SettledGraphSelection:
    """Choose the post-mutation selection without persistence or other I/O."""
    messages_by_identity = _validated_canonical_messages(messages)
    _validate_graph_mutation_input(
        messages_by_identity,
        removed_message_ids,
        selection_kind=selection_kind,
        selected_message_id=selected_message_id,
    )
    remaining_by_identity = {
        message_id: message
        for message_id, message in messages_by_identity.items()
        if message_id not in removed_message_ids
    }
    if any(
        message.parent_message_id in removed_message_ids
        for message in remaining_by_identity.values()
        if message.parent_message_id is not None
    ):
        _graph_contract_failure("Settlement graph removal must include descendants")

    return _decide_remaining_selection(
        remaining_by_identity,
        selected_message_id=selected_message_id,
        explicit_successor_message_id=explicit_successor_message_id,
    )


def _validated_canonical_messages(
    messages: tuple[SettlementGraphMessage, ...],
) -> dict[MessageId, SettlementGraphMessage]:
    messages_by_identity = {message.message_id: message for message in messages}
    if len(messages_by_identity) != len(messages):
        _graph_contract_failure("Settlement graph contains duplicate message identities")
    _validate_canonical_graph(messages_by_identity)
    return messages_by_identity


def _validate_graph_mutation_input(
    messages_by_identity: dict[MessageId, SettlementGraphMessage],
    removed_message_ids: frozenset[MessageId],
    *,
    selection_kind: RuntimeSelectionKind,
    selected_message_id: MessageId | None,
) -> None:
    if not removed_message_ids or not removed_message_ids.issubset(messages_by_identity):
        _graph_contract_failure("Settlement graph removal must name canonical messages")
    current_leaf_identities = _leaf_identities(messages_by_identity)
    if selection_kind == RuntimeSelectionKind.EMPTY:
        _graph_contract_failure("Empty settlement selection requires an empty graph")
    if (
        selection_kind != RuntimeSelectionKind.SELECTED_LEAF
        or selected_message_id is None
        or selected_message_id not in current_leaf_identities
    ):
        _graph_contract_failure("Selected settlement message must be a canonical leaf")


def _decide_remaining_selection(
    remaining_by_identity: dict[MessageId, SettlementGraphMessage],
    *,
    selected_message_id: MessageId | None,
    explicit_successor_message_id: MessageId | None,
) -> SettledGraphSelection:
    if not remaining_by_identity:
        return _empty_graph_selection(explicit_successor_message_id)

    remaining_leaf_identities = _leaf_identities(remaining_by_identity)
    if not remaining_leaf_identities:
        _graph_contract_failure(  # pragma: no cover - canonical non-empty acyclic graphs always contain a leaf
            "Remaining settlement graph has no leaf"
        )

    if explicit_successor_message_id is not None:
        if explicit_successor_message_id not in remaining_leaf_identities:
            _graph_contract_failure("Explicit settlement successor must be a remaining leaf")
        return SettledGraphSelection(
            kind=RuntimeSelectionKind.SELECTED_LEAF,
            message_id=explicit_successor_message_id,
        )

    if selected_message_id in remaining_leaf_identities:
        return SettledGraphSelection(
            kind=RuntimeSelectionKind.SELECTED_LEAF,
            message_id=selected_message_id,
        )

    newest_leaf_identity = max(
        remaining_leaf_identities,
        key=lambda message_id: (
            remaining_by_identity[message_id].created_at,
            message_id.int,
        ),
    )
    return SettledGraphSelection(
        kind=RuntimeSelectionKind.SELECTED_LEAF,
        message_id=newest_leaf_identity,
    )


def _empty_graph_selection(explicit_successor_message_id: MessageId | None) -> SettledGraphSelection:
    if explicit_successor_message_id is not None:
        _graph_contract_failure("An empty settlement graph cannot select an explicit successor")
    return SettledGraphSelection(kind=RuntimeSelectionKind.EMPTY, message_id=None)


def _validate_canonical_graph(messages_by_identity: dict[MessageId, SettlementGraphMessage]) -> None:
    for message in messages_by_identity.values():
        parent_identity = message.parent_message_id
        if parent_identity is not None and parent_identity not in messages_by_identity:
            _graph_contract_failure("Settlement graph contains a missing parent")

        visited = {message.message_id}
        while parent_identity is not None:
            if parent_identity in visited:
                _graph_contract_failure("Settlement graph contains a cycle")
            visited.add(parent_identity)
            parent_identity = messages_by_identity[parent_identity].parent_message_id


def _leaf_identities(messages_by_identity: dict[MessageId, SettlementGraphMessage]) -> set[MessageId]:
    parent_identities = {
        message.parent_message_id for message in messages_by_identity.values() if message.parent_message_id is not None
    }
    return set(messages_by_identity) - parent_identities


def _graph_contract_failure(message: str) -> None:
    raise AppException(ServerErrorCode.INTERNAL_ERROR, message)


class TerminalSettlementDecision(BaseModel):
    """Closed action effect x terminal input settlement product."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    terminal_input: TerminalSettlementInput
    effect: SettlementEffect
    settlement: TerminalSettlement


def assistant_persisted_settlement(
    *,
    action: DurableActionRecord,
    revision: SessionRevision,
    selection_kind: RuntimeSelectionKind,
    selected_message_id: MessageId | None,
    generation: SettlementGeneration,
    result: JsonObject,
) -> TerminalSettlementDecision:
    if revision != action.opened_revision + 1:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Durable assistant settlement revision must advance opened revision once",
        )
    if selection_kind != RuntimeSelectionKind.SELECTED_LEAF or selected_message_id is None:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Durable assistant settlement requires a selected leaf",
        )
    return _decision(
        action=action,
        terminal_input=TerminalSettlementInput.ASSISTANT_PERSISTED,
        revision=revision,
        selection_kind=selection_kind,
        selected_message_id=selected_message_id,
        generation=generation,
        result=result,
    )


def fallback_settlement(
    *,
    action: DurableActionRecord,
    generation: SettlementGeneration,
    result: JsonObject,
) -> TerminalSettlementDecision:
    return _decision(
        action=action,
        terminal_input=TerminalSettlementInput.FALLBACK,
        revision=action.opened_revision,
        selection_kind=action.fallback_selection_kind,
        selected_message_id=action.fallback_message_id,
        generation=generation,
        result=result,
    )


def expiry_settlement(
    *,
    action: DurableActionRecord,
    generation: SettlementGeneration,
    result: JsonObject,
) -> TerminalSettlementDecision:
    return _decision(
        action=action,
        terminal_input=TerminalSettlementInput.EXPIRY,
        revision=action.opened_revision,
        selection_kind=action.fallback_selection_kind,
        selected_message_id=action.fallback_message_id,
        generation=generation,
        result=result,
    )


def _decision(
    *,
    action: DurableActionRecord,
    terminal_input: TerminalSettlementInput,
    revision: SessionRevision,
    selection_kind: RuntimeSelectionKind,
    selected_message_id: MessageId | None,
    generation: SettlementGeneration,
    result: JsonObject,
) -> TerminalSettlementDecision:
    return TerminalSettlementDecision(
        terminal_input=terminal_input,
        effect=action.effect,
        settlement=TerminalSettlement(
            action_id=action.action_id,
            revision=revision,
            generation=generation,
            selection_kind=selection_kind,
            selected_message_id=selected_message_id,
            result=result,
        ),
    )

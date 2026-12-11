"""Shared orchestration for normal settled message graph deletion."""

from datetime import datetime

from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.chat_message_command import DeletedMessageGraph
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeHistoryStatus
from filomesa.domain.value_objects.durable_settlement_contract import (
    SettlementGraphMessage,
    decide_settled_graph_selection,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionRevision
from filomesa.usecase.common.persisted_mutation_command_execution import (
    execute_simple_conflict_claimed_mutation,
)
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationExecutionContext,
    PersistedMutationResult,
)


async def execute_settled_graph_delete(
    execution: PersistedMutationExecutionContext,
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    root_message_ids: tuple[MessageId, ...],
    explicit_successor_message_id: MessageId | None = None,
) -> PersistedMutationResult[DeletedMessageGraph]:
    """Decide selection, claim the revision, stage settlement, and delete."""

    async def mutate(next_revision: SessionRevision) -> DeletedMessageGraph:
        return await stage_settled_graph_delete(
            uow=uow,
            session=session,
            expected_revision=expected_revision,
            next_revision=next_revision,
            root_message_ids=root_message_ids,
            explicit_successor_message_id=explicit_successor_message_id,
        )

    return await execute_simple_conflict_claimed_mutation(
        execution,
        uow=uow,
        session=session,
        expected_revision=expected_revision,
        command=mutate,
    )


async def stage_settled_graph_delete(
    *,
    uow: UnitOfWorkInterface,
    session: ChatSession,
    expected_revision: SessionRevision,
    next_revision: SessionRevision,
    root_message_ids: tuple[MessageId, ...],
    explicit_successor_message_id: MessageId | None = None,
) -> DeletedMessageGraph:
    """Stage a normal settled selection and delete after the caller claims revision."""
    settlement = await uow.durable_action_query.get_settlement(session.id)
    if settlement is None:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Session settlement is missing")
    if (
        settlement.status != RuntimeHistoryStatus.SETTLED
        or settlement.settled_revision != expected_revision
        or settlement.selection_kind is None
    ):
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT)

    messages = await uow.chat_message_list.list_session_messages(
        session.id,
        offset=0,
        limit=None,
        order="asc",
    )
    graph_messages = tuple(
        SettlementGraphMessage(
            message_id=_required_message_id(message.id),
            parent_message_id=message.parent_chat_message_id,
            created_at=_required_created_at(message.created_at),
        )
        for message in messages
    )
    removed_identities = _removed_message_ids(graph_messages, root_message_ids)
    selection = decide_settled_graph_selection(
        selection_kind=settlement.selection_kind,
        selected_message_id=settlement.selected_message_id,
        messages=graph_messages,
        removed_message_ids=removed_identities,
        explicit_successor_message_id=explicit_successor_message_id,
    )

    deleted = await uow.chat_message_command.remove_settled_session_message_graph(
        session.id,
        root_message_ids,
        expected_revision,
        next_revision,
        selection,
    )
    if (
        deleted.root_message_ids != root_message_ids
        or frozenset((*deleted.root_message_ids, *deleted.descendant_message_ids)) != removed_identities
    ):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Settled graph delete plan changed after claim")
    return deleted


def _removed_message_ids(
    messages: tuple[SettlementGraphMessage, ...],
    root_message_ids: tuple[MessageId, ...],
) -> frozenset[MessageId]:
    removed = set(root_message_ids)
    changed = True
    while changed:
        changed = False
        for message in messages:
            if message.parent_message_id in removed and message.message_id not in removed:
                removed.add(message.message_id)
                changed = True
    return frozenset(removed)


def _required_message_id(message_id: MessageId | None) -> MessageId:
    if message_id is None:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Canonical message is missing its identity")
    return message_id


def _required_created_at(created_at: datetime | None) -> datetime:
    if created_at is None:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Canonical message is missing its creation time")
    return created_at

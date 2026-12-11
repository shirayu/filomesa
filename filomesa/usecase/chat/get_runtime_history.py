"""Canonical settled runtime history and comparison probe use cases."""

from datetime import datetime
from math import ceil
from typing import NoReturn

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionRecord,
    SessionSettlementRecord,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionState,
    RuntimeHistorySettledStatus,
    RuntimeHistoryStatus,
    RuntimeHistoryUnsettledStatus,
)
from filomesa.domain.value_objects.identifiers import ExecutionId, SessionId, UserId
from filomesa.domain.value_objects.runtime_history_contract import (
    RuntimeHistoryActionSettlement,
    RuntimeHistoryProbeSettled,
    RuntimeHistoryProbeUnsettled,
    RuntimeHistorySettled,
    RuntimeHistoryUnsettled,
    RuntimeWorkflowHistory,
)
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionLogQuery,
    WorkflowExecutionCursor,
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)
from filomesa.usecase.chat.runtime_history_graph import validated_runtime_selection
from filomesa.usecase.common.chat import get_session_for_user
from filomesa.usecase.common.media_part_metadata import MediaPartMetadataMap, load_media_part_metadata
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetRuntimeHistoryRequest(UseCaseRequest):
    session_id: SessionId
    user_id: UserId


class GetRuntimeHistorySettledResult(UseCaseResponse):
    """Settled runtime history plus the asset metadata its message responses need."""

    history: RuntimeHistorySettled
    media_part_metadata: MediaPartMetadataMap


class GetRuntimeHistoryUseCase:
    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(
        self,
        request: GetRuntimeHistoryRequest,
    ) -> GetRuntimeHistorySettledResult | RuntimeHistoryUnsettled:
        async with self._uow:
            snapshot = await load_runtime_history_snapshot(self._uow, request)
            if isinstance(snapshot, RuntimeHistoryUnsettled):
                return snapshot
            media_part_metadata = await load_media_part_metadata(self._uow, request.user_id, snapshot.messages)
            return GetRuntimeHistorySettledResult(history=snapshot, media_part_metadata=media_part_metadata)


class ProbeRuntimeHistoryUseCase:
    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(
        self,
        request: GetRuntimeHistoryRequest,
    ) -> RuntimeHistoryProbeSettled | RuntimeHistoryProbeUnsettled:
        async with self._uow:
            await get_session_for_user(
                self._uow.chat_session_query,
                request.session_id,
                request.user_id,
            )
            db_now = await self._uow.durable_action_query.get_db_now()
            settlement = await self._uow.durable_action_query.get_settlement(request.session_id)
            if settlement is None:
                _contract_failure("Runtime history settlement is missing")
            active = await self._uow.durable_action_query.get_active_action(request.session_id)
            if settlement.status == RuntimeHistoryStatus.UNSETTLED or active is not None:
                unsettled = _unsettled(
                    request.session_id,
                    db_now,
                    _retry_deadline(active, db_now),
                )
                return RuntimeHistoryProbeUnsettled(
                    status=RuntimeHistoryUnsettledStatus.UNSETTLED,
                    retry_deadline_utc=unsettled.retry_deadline_utc,
                    minimum_retry_after_ms=unsettled.minimum_retry_after_ms,
                )
            if settlement.settled_revision is None:
                _contract_failure("Settled runtime history has no revision")
            return RuntimeHistoryProbeSettled(
                status=RuntimeHistorySettledStatus.SETTLED,
                revision=settlement.settled_revision,
                settlement_generation=settlement.settlement_generation,
            )


def _retry_deadline(action: DurableActionRecord | None, db_now: datetime) -> datetime:
    if action is None:
        return db_now
    if action.state == DurableActionState.OPEN:
        return action.claim_deadline
    if action.lease_deadline is None:
        _contract_failure("Active durable action has no retry deadline")
    return action.lease_deadline


def _unsettled(session_id: SessionId, db_now: datetime, retry_deadline: datetime) -> RuntimeHistoryUnsettled:
    delay_ms = max(0, ceil((retry_deadline - db_now).total_seconds() * 1000))
    return RuntimeHistoryUnsettled(
        status=RuntimeHistoryUnsettledStatus.UNSETTLED,
        session_id=session_id,
        retry_deadline_utc=retry_deadline,
        minimum_retry_after_ms=delay_ms,
    )


async def load_runtime_history_snapshot(
    uow: UnitOfWorkInterface,
    request: GetRuntimeHistoryRequest,
) -> RuntimeHistorySettled | RuntimeHistoryUnsettled:
    """Load canonical runtime history using an already-open unit of work."""
    session = await get_session_for_user(
        uow.chat_session_query,
        request.session_id,
        request.user_id,
    )
    db_now = await uow.durable_action_query.get_db_now()
    initial = await _required_settlement(uow, request.session_id)
    active = await uow.durable_action_query.get_active_action(request.session_id)
    if initial.status == RuntimeHistoryStatus.UNSETTLED or active is not None:
        return _unsettled(request.session_id, db_now, _retry_deadline(active, db_now))

    messages = await uow.chat_message_list.list_session_messages(
        request.session_id,
        offset=0,
        limit=None,
        order="asc",
    )
    workflow_history = await _load_workflow_history(uow, request)
    final = await _required_settlement(uow, request.session_id)
    final_active = await uow.durable_action_query.get_active_action(request.session_id)
    final_session = await get_session_for_user(
        uow.chat_session_query,
        request.session_id,
        request.user_id,
    )
    if (
        _settlement_identity(initial) != _settlement_identity(final)
        or final_active is not None
        or final_session.revision != session.revision
    ):
        return _unsettled(
            request.session_id,
            db_now,
            _retry_deadline(final_active, db_now),
        )
    if final.settled_revision != session.revision:
        _contract_failure("Runtime history revision identity mismatch")

    selection = validated_runtime_selection(final, messages)
    action_settlement = await _runtime_history_action_settlement(uow, final)
    return RuntimeHistorySettled(
        status=RuntimeHistorySettledStatus.SETTLED,
        session_id=request.session_id,
        revision=session.revision,
        settlement_generation=final.settlement_generation,
        selection=selection,
        messages=tuple(messages),
        workflow_history=workflow_history,
        action_settlement=action_settlement,
    )


async def _required_settlement(uow: UnitOfWorkInterface, session_id: SessionId) -> SessionSettlementRecord:
    settlement = await uow.durable_action_query.get_settlement(session_id)
    if settlement is None:
        _contract_failure("Runtime history settlement is missing")
    return settlement


def _settlement_identity(settlement: SessionSettlementRecord) -> tuple[object, ...]:
    return (
        settlement.session_id,
        settlement.status,
        settlement.settled_revision,
        settlement.settlement_generation,
        settlement.selection_kind,
        settlement.selected_message_id,
        settlement.settled_action_id,
    )


async def _runtime_history_action_settlement(
    uow: UnitOfWorkInterface,
    settlement: SessionSettlementRecord,
) -> RuntimeHistoryActionSettlement | None:
    if (
        settlement.status != RuntimeHistoryStatus.SETTLED
        or settlement.settled_revision is None
        or settlement.selected_message_id is None
        or settlement.settled_action_id is None
    ):
        return None
    action = await uow.durable_action_query.get_owner_scoped_terminal_action(
        session_id=settlement.session_id,
        action_id=settlement.settled_action_id,
    )
    if action.terminal_result is None:
        _contract_failure("Settlement header cause action has no terminal result")
    return RuntimeHistoryActionSettlement(
        action_id=action.action_id,
        action_kind=action.kind,
        revision=settlement.settled_revision,
        settlement_generation=settlement.settlement_generation,
        selected_message_id=settlement.selected_message_id,
        terminal_result=action.terminal_result,
    )


async def _load_workflow_history(
    uow: UnitOfWorkInterface,
    request: GetRuntimeHistoryRequest,
) -> tuple[RuntimeWorkflowHistory, ...]:
    executions: list[WorkflowExecutionRecord] = []
    cursor: WorkflowExecutionCursor | None = None
    seen_cursors: set[WorkflowExecutionCursor] = set()
    while True:
        page, next_cursor = await uow.workflow_execution_query.list_execution_logs(
            request.user_id,
            ExecutionLogQuery(
                session_id=request.session_id,
                limit=PaginationSettings.DEFAULT_RUNTIME_HISTORY_LIMIT,
                cursor=cursor,
            ),
        )
        executions.extend(page)
        if next_cursor is None:
            break
        if next_cursor in seen_cursors:
            _contract_failure("Workflow history cursor did not advance")
        seen_cursors.add(next_cursor)
        cursor = next_cursor

    steps = await uow.workflow_execution_query.list_step_records(
        request.user_id,
        [execution.execution_id for execution in executions],
    )
    steps_by_execution: dict[ExecutionId, list[WorkflowExecutionStepRecord]] = {
        execution.execution_id: [] for execution in executions
    }
    for step in steps:
        if step.execution_id not in steps_by_execution:
            _contract_failure("Workflow step has no runtime execution")
        steps_by_execution[step.execution_id].append(step)
    return tuple(
        RuntimeWorkflowHistory(
            execution=execution,
            steps=tuple(steps_by_execution[execution.execution_id]),
        )
        for execution in executions
    )


def _contract_failure(message: str) -> NoReturn:
    raise AppException(ServerErrorCode.INTERNAL_ERROR, message)

"""Workflow execution append helpers."""

from __future__ import annotations

from typing import Any, cast

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState
from filomesa.domain.value_objects.identifiers import SessionId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ActionOwnedWorkflowExecutionAppend,
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)
from filomesa.infrastructure.database.models import DurableChatActionModel as InfraDurableChatAction
from filomesa.infrastructure.database.models import WorkflowExecution as InfraWorkflowExecution
from filomesa.infrastructure.database.models import WorkflowExecutionStep as InfraWorkflowExecutionStep
from filomesa.infrastructure.database.repositories.durable_action_admission import lock_session_by_id

_ACTIVE_ACTION_STATES = (DurableActionState.OPEN, DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)
_ACTION_STATE = cast(Any, InfraDurableChatAction.state)


async def append_action_owned_execution(
    db_session: AsyncSession,
    command: ActionOwnedWorkflowExecutionAppend,
) -> bool:
    """Append execution history when the durable action proof is still current."""
    execution_record = command.execution_record
    if not await lock_session_by_id(db_session, session_id=execution_record.session_id):
        return False
    action_stmt = (
        select(InfraDurableChatAction.id)
        .where(
            InfraDurableChatAction.id == command.action_id,
            InfraDurableChatAction.session_id == execution_record.session_id,
            _ACTION_STATE.in_(_ACTIVE_ACTION_STATES),
            InfraDurableChatAction.claim_owner_id == command.owner_id,
            InfraDurableChatAction.fence == command.fence,
            InfraDurableChatAction.opened_revision == command.opened_revision,
            InfraDurableChatAction.lease_deadline == command.lease_deadline,
            InfraDurableChatAction.lease_deadline > func.clock_timestamp(),
            InfraDurableChatAction.write_epoch_id == command.write_epoch_id,
            InfraDurableChatAction.write_epoch_id == func.current_runtime_write_epoch_id(),
        )
        .with_for_update()
    )
    action_result = await db_session.execute(action_stmt)
    if action_result.scalar_one_or_none() is None:
        return False

    try:
        async with db_session.begin_nested():
            db_session.add(build_execution_row(execution_record, binding=command))
            add_step_rows(db_session, execution_record, command.step_records)
            await db_session.flush()
    except IntegrityError as exc:
        if await has_duplicate_natural_key_with_binding(db_session, command):
            return True
        if await has_duplicate_natural_key(db_session, execution_record):
            return False
        raise exc
    return True


async def has_active_action_for_session(db_session: AsyncSession, session_id: SessionId) -> bool:
    """Return whether a session currently has an active durable action."""
    active_stmt = (
        select(InfraDurableChatAction.id)
        .where(
            InfraDurableChatAction.session_id == session_id,
            _ACTION_STATE.in_(_ACTIVE_ACTION_STATES),
        )
        .limit(1)
    )
    active_result = await db_session.execute(active_stmt)
    return active_result.scalar_one_or_none() is not None


def build_execution_row(
    execution_record: WorkflowExecutionRecord,
    *,
    binding: ActionOwnedWorkflowExecutionAppend | None = None,
) -> InfraWorkflowExecution:
    values: dict[str, Any] = {
        "execution_id": execution_record.execution_id,
        "session_id": execution_record.session_id,
        "run_id": execution_record.run_id,
        "workflow_id": execution_record.workflow_id,
        "event_id": execution_record.event_id,
        "trigger": execution_record.trigger,
        "emission_index": execution_record.emission_index,
        "status": execution_record.status,
        "started_at": execution_record.started_at,
        "ended_at": execution_record.ended_at,
        "error_code": execution_record.error_code,
        "summary": execution_record.summary,
    }
    if binding is not None:
        values.update(
            {
                "action_id": binding.action_id,
                "action_owner_id": binding.owner_id,
                "action_fence": binding.fence,
                "action_opened_revision": binding.opened_revision,
                "action_lease_deadline": binding.lease_deadline,
                "action_write_epoch_id": binding.write_epoch_id,
            }
        )
    return InfraWorkflowExecution(**values)


def add_step_rows(
    db_session: AsyncSession,
    execution_record: WorkflowExecutionRecord,
    step_records: list[WorkflowExecutionStepRecord],
) -> None:
    for step_record in step_records:
        if step_record.execution_id != execution_record.execution_id:
            raise ValueError("step execution_id must match parent execution_id")
        db_session.add(
            InfraWorkflowExecutionStep(
                execution_id=step_record.execution_id,
                step_index=step_record.step_index,
                step_id=step_record.step_id,
                step_type=step_record.step_type,
                control=step_record.control,
                started_at=step_record.started_at,
                ended_at=step_record.ended_at,
                error_code=step_record.error_code,
            )
        )


async def has_duplicate_natural_key(db_session: AsyncSession, execution_record: WorkflowExecutionRecord) -> bool:
    duplicate_stmt = select(InfraWorkflowExecution.execution_id).where(
        InfraWorkflowExecution.session_id == execution_record.session_id,
        InfraWorkflowExecution.run_id == execution_record.run_id,
        InfraWorkflowExecution.workflow_id == execution_record.workflow_id,
        InfraWorkflowExecution.event_id == execution_record.event_id,
        InfraWorkflowExecution.trigger == execution_record.trigger,
        InfraWorkflowExecution.emission_index == execution_record.emission_index,
    )
    duplicate_result = await db_session.execute(duplicate_stmt)
    return duplicate_result.scalar_one_or_none() is not None


async def has_duplicate_natural_key_with_binding(
    db_session: AsyncSession,
    command: ActionOwnedWorkflowExecutionAppend,
) -> bool:
    execution_record = command.execution_record
    duplicate_stmt = select(InfraWorkflowExecution.execution_id).where(
        InfraWorkflowExecution.session_id == execution_record.session_id,
        InfraWorkflowExecution.run_id == execution_record.run_id,
        InfraWorkflowExecution.workflow_id == execution_record.workflow_id,
        InfraWorkflowExecution.event_id == execution_record.event_id,
        InfraWorkflowExecution.trigger == execution_record.trigger,
        InfraWorkflowExecution.emission_index == execution_record.emission_index,
        InfraWorkflowExecution.action_id == command.action_id,
        InfraWorkflowExecution.action_owner_id == command.owner_id,
        InfraWorkflowExecution.action_fence == command.fence,
        InfraWorkflowExecution.action_opened_revision == command.opened_revision,
        InfraWorkflowExecution.action_lease_deadline == command.lease_deadline,
        InfraWorkflowExecution.action_write_epoch_id == command.write_epoch_id,
    )
    duplicate_result = await db_session.execute(duplicate_stmt)
    return duplicate_result.scalar_one_or_none() is not None

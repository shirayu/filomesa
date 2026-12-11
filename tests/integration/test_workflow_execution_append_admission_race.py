"""Race coverage for workflow execution append admission."""

from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import RegenerateActionTarget
from filomesa.domain.value_objects.durable_action_state import NewDurableAction
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ExecutionLogQuery,
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from tests.factories import AsyncSessionFixture, make_session_revision, validate_async_session
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


def _build_session(session_id: uuid.UUID, user_id: uuid.UUID, at: datetime) -> DomainChatSession:
    return DomainChatSession(
        id=session_id,
        user_id=user_id,
        title="workflow append admission race",
        created_at=at,
        last_activity=at,
        metadata=ChatSessionMetadata(message_count=0, models_used=None),
    )


def _build_execution(
    *,
    execution_id: str,
    session_id: uuid.UUID,
    workflow_id: uuid.UUID,
    run_id: str,
    event_id: str,
    started_at: datetime,
) -> WorkflowExecutionRecord:
    return WorkflowExecutionRecord(
        execution_id=execution_id,
        session_id=session_id,
        run_id=run_id,
        workflow_id=workflow_id,
        event_id=event_id,
        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
        emission_index=0,
        status=WorkflowExecutionStatus.COMPLETED,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        error_code=None,
        summary={"ok": True},
    )


def _build_step(execution_id: str, step_index: int, started_at: datetime) -> WorkflowExecutionStepRecord:
    return WorkflowExecutionStepRecord(
        execution_id=execution_id,
        step_index=step_index,
        step_id=f"step-{step_index}",
        step_type=WorkflowStepType.NOTIFY_USER,
        control=WorkflowControl.CONTINUE,
        started_at=started_at,
        ended_at=started_at + timedelta(seconds=1),
        error_code=None,
    )


def _active_session(uow: object) -> AsyncSessionFixture:
    session = getattr(uow, "_session", None)
    if session is None:
        raise AssertionError("UnitOfWork session is not active")
    return validate_async_session(session)


def _tree_stable_action(*, session_id: uuid.UUID, user_id: uuid.UUID) -> NewDurableAction:
    target = RegenerateActionTarget(
        action_kind=DurableActionKind.REGENERATE,
        source_assistant_message_id=uuid.uuid4(),
        parent_user_message_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
    )
    return NewDurableAction(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.REGENERATE,
        effect=SettlementEffect.TREE_STABLE,
        target=target,
        target_digest=hashlib.sha256(
            json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        assistant_message_id=target.assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(1),
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )


@pytest.mark.asyncio
async def test_append_execution_session_lock_blocks_concurrent_action_open(
    integration_database_url: str,
) -> None:
    """Legacy append and action open share the session admission serialization boundary."""
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    suffix = uuid.uuid4().hex[:8]
    execution_id = f"exec-race-unbound-{suffix}"
    user_id: uuid.UUID | None = None
    session_id = uuid.uuid4()
    now = datetime.now(UTC)

    try:
        setup = create_runtime_write_uow(sessions)
        async with setup:
            user = await setup.user.create_user(
                username=f"race_{suffix}",
                email=f"race_{suffix}@example.com",
                role=UserRole.USER,
            )
            assert user.id is not None
            user_id = user.id
            await setup.chat_session_command.create_session(_build_session(session_id, user_id, now))
            await setup.commit()

        assert user_id is not None
        execution = _build_execution(
            execution_id=execution_id,
            session_id=session_id,
            workflow_id=uuid.uuid4(),
            run_id=f"run-race-{suffix}",
            event_id=f"evt-race-{suffix}",
            started_at=now,
        )
        action = _tree_stable_action(session_id=session_id, user_id=user_id)

        async def append_unbound() -> bool:
            uow = create_runtime_write_uow(sessions)
            async with uow:
                persisted = await uow.workflow_execution_command.append_execution(
                    user_id,
                    execution,
                    [_build_step(execution.execution_id, index, execution.started_at) for index in range(3_000)],
                )
                await uow.commit()
                return persisted

        async def open_action_with_short_lock_timeout() -> str:
            await asyncio.sleep(0.05)  # lint: allow-real-sleep - stagger open against the real DB row lock
            uow = create_runtime_write_uow(sessions)
            async with uow:
                await _active_session(uow).execute(text("SET LOCAL lock_timeout = '25ms'"))
                try:
                    opened = await uow.durable_action.open_action(action)
                    await uow.commit()
                except DBAPIError as exc:
                    await uow.rollback()
                    if "lock timeout" in str(exc).lower():
                        return "lock-timeout"
                    raise
                return "opened" if opened is not None else "not-opened"

        persisted, open_result = await asyncio.gather(append_unbound(), open_action_with_short_lock_timeout())

        assert persisted is True
        assert open_result == "lock-timeout"

        verify = create_runtime_write_uow(sessions)
        async with verify:
            records, cursor = await verify.workflow_execution_query.list_execution_logs(
                user_id,
                ExecutionLogQuery(session_id=session_id, limit=10),
            )
            assert [record.execution_id for record in records] == [execution_id]
            assert cursor is None
            steps = await verify.workflow_execution_query.list_step_records(user_id, [execution_id])
            assert len(steps) == 3_000
            assert await verify.durable_action.get_action(action.action_id) is None

        retry = create_runtime_write_uow(sessions)
        async with retry:
            opened = await retry.durable_action.open_action(action)
            await retry.commit()
            assert opened is not None
    finally:
        await engine.dispose()

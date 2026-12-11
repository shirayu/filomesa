"""Barrier race coverage for workflow append drain transactions."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.value_objects.durable_action_state import TerminalSettlement
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeSelectionKind
from filomesa.domain.value_objects.identifiers import (
    ActionOwnerId,
)
from filomesa.domain.value_objects.workflow_execution_history_models import ExecutionLogQuery
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.integration.test_helpers import create_committed_test_user
from tests.integration.test_workflow_execution_action_owned_append import (
    _action_owned_command,
    _active_session,
    _build_execution,
    _build_session,
    _build_step,
    _create_claimed_action,
)


@pytest.mark.asyncio
async def test_terminalize_waits_for_in_flight_bound_append_before_settlement(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    context = await _prepare_claimed_context(sessions)
    append_holds_lock = asyncio.Event()
    release_append = asyncio.Event()
    started_at = datetime.now(UTC)
    execution = _build_execution(
        execution_id="exec-terminal-barrier",
        session_id=context["session_id"],
        workflow_id=uuid.uuid4(),
        run_id="run-terminal-barrier",
        event_id="evt-terminal-barrier",
        started_at=started_at,
    )

    async def append_and_hold() -> bool:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            persisted = await uow.workflow_execution_command.append_action_owned_execution(
                _command_with_steps(context, execution, step_count=16)
            )
            append_holds_lock.set()
            await release_append.wait()
            await uow.commit()
            return persisted

    async def terminalize_with_short_lock_timeout() -> str:
        await append_holds_lock.wait()
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await _active_session(uow).execute(text("SET LOCAL lock_timeout = '25ms'"))
            await _set_terminal_clock(uow)
            try:
                terminalized = await uow.durable_action.terminalize_action(
                    action_id=context["action_id"],
                    owner_id=context["owner_id"],
                    fence=make_action_fence(1),
                    opened_revision=make_session_revision(2),
                    settlement=_terminal_settlement(context["action_id"], "terminal-timeout"),
                )
                await uow.commit()
            except DBAPIError as exc:
                await uow.rollback()
                if "lock timeout" in str(exc).lower():
                    return "lock-timeout"
                raise
            return "terminalized" if terminalized else "rejected"

    try:
        append_task = asyncio.create_task(append_and_hold())
        timeout_result = await terminalize_with_short_lock_timeout()
        release_append.set()
        assert await append_task is True
        assert timeout_result == "lock-timeout"

        terminal_uow = create_runtime_write_uow(sessions)
        async with terminal_uow:
            await _set_terminal_clock(terminal_uow)
            assert await terminal_uow.durable_action.terminalize_action(
                action_id=context["action_id"],
                owner_id=context["owner_id"],
                fence=make_action_fence(1),
                opened_revision=make_session_revision(2),
                settlement=_terminal_settlement(context["action_id"], "terminal-after-drain"),
            )
            assert not await terminal_uow.workflow_execution_command.append_action_owned_execution(
                _command_with_steps(
                    context,
                    _build_execution(
                        execution_id="exec-terminal-late",
                        session_id=context["session_id"],
                        workflow_id=uuid.uuid4(),
                        run_id="run-terminal-late",
                        event_id="evt-terminal-late",
                        started_at=started_at + timedelta(seconds=1),
                    ),
                    step_count=1,
                )
            )
            await terminal_uow.commit()

        verify = create_runtime_write_uow(sessions)
        async with verify:
            snapshot = await _terminal_full_state_snapshot(
                _active_session(verify),
                session_id=context["session_id"],
                action_id=context["action_id"],
                execution_id=execution.execution_id,
            )
            records, _ = await verify.workflow_execution_query.list_execution_logs(
                context["user_id"],
                ExecutionLogQuery(session_id=context["session_id"], limit=10),
            )
            snapshot["public_projection_exposes_action_fence"] = any(
                hasattr(record, "action_fence") or hasattr(record, "action_write_epoch_id") for record in records
            )
        assert snapshot == {
            "workflow_execution_ids": ["exec-terminal-barrier"],
            "workflow_step_count": 16,
            "action_state": "closed",
            "terminal_result": {"status": "terminal-after-drain"},
            "settlement": {
                "status": "settled",
                "settled_revision": 2,
                "settlement_generation": 2,
                "selection_kind": "empty",
                "selected_message_id": None,
            },
            "public_projection_exposes_action_fence": False,
        }
    finally:
        release_append.set()
        await engine.dispose()


@pytest.mark.asyncio
async def test_owner_delete_waits_for_in_flight_bound_append_before_cascade(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    context = await _prepare_claimed_context(sessions)
    append_holds_lock = asyncio.Event()
    release_append = asyncio.Event()
    started_at = datetime.now(UTC)
    execution = _build_execution(
        execution_id="exec-delete-barrier",
        session_id=context["session_id"],
        workflow_id=uuid.uuid4(),
        run_id="run-delete-barrier",
        event_id="evt-delete-barrier",
        started_at=started_at,
    )

    async def append_and_hold() -> bool:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            persisted = await uow.workflow_execution_command.append_action_owned_execution(
                _command_with_steps(context, execution, step_count=8)
            )
            append_holds_lock.set()
            await release_append.wait()
            await uow.commit()
            return persisted

    async def delete_with_short_lock_timeout() -> str:
        await append_holds_lock.wait()
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await _active_session(uow).execute(text("SET LOCAL lock_timeout = '25ms'"))
            try:
                deleted = await uow.chat_session_command.delete_session_for_user(
                    context["user_id"],
                    context["session_id"],
                    expected_revision=make_session_revision(1),
                )
                await uow.commit()
            except DBAPIError as exc:
                await uow.rollback()
                if "lock timeout" in str(exc).lower():
                    return "lock-timeout"
                raise
            return "deleted" if deleted else "rejected"

    try:
        append_task = asyncio.create_task(append_and_hold())
        timeout_result = await delete_with_short_lock_timeout()
        release_append.set()
        assert await append_task is True
        assert timeout_result == "lock-timeout"

        pre_delete = create_runtime_write_uow(sessions)
        async with pre_delete:
            assert await _delete_snapshot(_active_session(pre_delete), context["session_id"]) == {
                "session_exists": True,
                "durable_action_rows": 1,
                "settlement_rows": 1,
                "workflow_execution_rows": 1,
                "workflow_step_rows": 8,
            }

        delete_uow = create_runtime_write_uow(sessions)
        async with delete_uow:
            assert await delete_uow.chat_session_command.delete_session_for_user(
                context["user_id"],
                context["session_id"],
                expected_revision=make_session_revision(1),
            )
            await delete_uow.commit()

        verify = create_runtime_write_uow(sessions)
        async with verify:
            assert await _delete_snapshot(_active_session(verify), context["session_id"]) == {
                "session_exists": False,
                "durable_action_rows": 0,
                "settlement_rows": 0,
                "workflow_execution_rows": 0,
                "workflow_step_rows": 0,
            }
    finally:
        release_append.set()
        await engine.dispose()


async def _prepare_claimed_context(sessions: async_sessionmaker[AsyncSession]) -> dict[str, Any]:
    user_uow = create_runtime_write_uow(sessions)
    user_id = await create_committed_test_user(user_uow)
    session_id = uuid.uuid4()
    owner_id: ActionOwnerId = uuid.uuid4()
    now = datetime.now(UTC)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        db_session = _active_session(setup)
        await setup.chat_session_command.create_session(_build_session(session_id, user_id, now))
        await db_session.flush()
        action_id, epoch_id, lease_deadline = await _create_claimed_action(
            db_session,
            user_id=user_id,
            session_id=session_id,
            owner_id=owner_id,
        )
        await db_session.execute(
            text(
                """
                UPDATE chat_session_settlements
                SET status = 'unsettled',
                    settled_revision = NULL,
                    selection_kind = NULL,
                    selected_message_id = NULL
                WHERE session_id = :session_id
                """
            ),
            {"session_id": session_id},
        )
        await setup.commit()
    return {
        "user_id": user_id,
        "session_id": session_id,
        "owner_id": owner_id,
        "action_id": action_id,
        "epoch_id": epoch_id,
        "lease_deadline": lease_deadline,
    }


def _command_with_steps(
    context: dict[str, Any],
    execution: Any,
    *,
    step_count: int,
) -> Any:
    command = _action_owned_command(
        action_id=context["action_id"],
        owner_id=context["owner_id"],
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        lease_deadline=context["lease_deadline"],
        write_epoch_id=context["epoch_id"],
        execution=execution,
    )
    return command.model_copy(
        update={
            "step_records": [
                _build_step(execution.execution_id, execution.started_at).model_copy(
                    update={"step_index": index, "step_id": f"step-{index}"}
                )
                for index in range(step_count)
            ]
        }
    )


def _terminal_settlement(action_id: uuid.UUID, status: str) -> TerminalSettlement:
    return TerminalSettlement(
        action_id=action_id,
        revision=make_session_revision(2),
        generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.EMPTY,
        selected_message_id=None,
        result={"status": status},
    )


async def _set_terminal_clock(uow: SqlAlchemyUnitOfWork) -> None:
    await _active_session(uow).execute(
        text("SELECT set_config('app.durable_action_test_clock', :clock_value, true)"),
        {"clock_value": datetime(2035, 1, 1, 12, 1, tzinfo=UTC).isoformat()},
    )


async def _terminal_full_state_snapshot(
    db_session: AsyncSession,
    *,
    session_id: uuid.UUID,
    action_id: uuid.UUID,
    execution_id: str,
) -> dict[str, Any]:
    execution_ids = (
        (
            await db_session.execute(
                text(
                    "SELECT execution_id FROM workflow_executions WHERE session_id = :session_id ORDER BY execution_id"
                ),
                {"session_id": session_id},
            )
        )
        .scalars()
        .all()
    )
    workflow_step_count = (
        await db_session.execute(
            text("SELECT count(*) FROM workflow_execution_steps WHERE execution_id = :execution_id"),
            {"execution_id": execution_id},
        )
    ).scalar_one()
    action_row = (
        (
            await db_session.execute(
                text("SELECT state, terminal_result FROM durable_chat_actions WHERE id = :action_id"),
                {"action_id": action_id},
            )
        )
        .mappings()
        .one()
    )
    settlement_row = (
        (
            await db_session.execute(
                text(
                    """
                SELECT status, settled_revision, settlement_generation, selection_kind, selected_message_id
                FROM chat_session_settlements
                WHERE session_id = :session_id
                """
                ),
                {"session_id": session_id},
            )
        )
        .mappings()
        .one()
    )
    return {
        "workflow_execution_ids": list(execution_ids),
        "workflow_step_count": workflow_step_count,
        "action_state": action_row["state"],
        "terminal_result": action_row["terminal_result"],
        "settlement": dict(settlement_row),
    }


async def _delete_snapshot(db_session: AsyncSession, session_id: uuid.UUID) -> dict[str, Any]:
    return {
        "session_exists": bool(
            (
                await db_session.execute(
                    text("SELECT 1 FROM chat_sessions WHERE id = :session_id"),
                    {"session_id": session_id},
                )
            ).scalar_one_or_none()
        ),
        "durable_action_rows": await _count_rows(db_session, "durable_chat_actions", session_id),
        "settlement_rows": await _count_rows(db_session, "chat_session_settlements", session_id),
        "workflow_execution_rows": await _count_rows(db_session, "workflow_executions", session_id),
        "workflow_step_rows": int(
            (
                await db_session.execute(
                    text(
                        """
                        SELECT count(*)
                        FROM workflow_execution_steps
                        WHERE execution_id IN (
                            SELECT execution_id FROM workflow_executions WHERE session_id = :session_id
                        )
                        """
                    ),
                    {"session_id": session_id},
                )
            ).scalar_one()
        ),
    }


async def _count_rows(db_session: AsyncSession, table: str, session_id: uuid.UUID) -> int:
    statement_by_table = {
        "chat_session_settlements": text(
            "SELECT count(*) FROM chat_session_settlements WHERE session_id = :session_id"
        ),
        "workflow_executions": text("SELECT count(*) FROM workflow_executions WHERE session_id = :session_id"),
        "durable_chat_actions": text("SELECT count(*) FROM durable_chat_actions WHERE session_id = :session_id"),
    }
    return int((await db_session.execute(statement_by_table[table], {"session_id": session_id})).scalar_one())

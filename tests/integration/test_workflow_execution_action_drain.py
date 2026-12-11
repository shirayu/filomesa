"""Integration coverage for workflow append drain and late append rejection."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text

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
from tests.integration.test_helpers import create_committed_test_user
from tests.integration.test_workflow_execution_action_owned_append import (
    _action_owned_command,
    _active_session,
    _build_execution,
    _build_session,
    _create_claimed_action,
)


@pytest.mark.asyncio
async def test_terminalize_drains_bound_workflow_appends_and_rejects_late_append(
    pg_uow: SqlAlchemyUnitOfWork,
) -> None:
    user_id = await create_committed_test_user(pg_uow)
    session_id = uuid.uuid4()
    owner_id: ActionOwnerId = uuid.uuid4()
    now = datetime.now(UTC)

    async with pg_uow:
        db_session = _active_session(pg_uow)
        await pg_uow.chat_session_command.create_session(_build_session(session_id, user_id, now))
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
        first = _build_execution(
            execution_id="exec-before-terminal",
            session_id=session_id,
            workflow_id=uuid.uuid4(),
            run_id="run-before-terminal",
            event_id="evt-before-terminal",
            started_at=now,
        )
        late = _build_execution(
            execution_id="exec-after-terminal",
            session_id=session_id,
            workflow_id=uuid.uuid4(),
            run_id="run-after-terminal",
            event_id="evt-after-terminal",
            started_at=now + timedelta(seconds=1),
        )

        assert await pg_uow.workflow_execution_command.append_action_owned_execution(
            _action_owned_command(
                action_id=action_id,
                owner_id=owner_id,
                fence=make_action_fence(1),
                opened_revision=make_session_revision(2),
                lease_deadline=lease_deadline,
                write_epoch_id=epoch_id,
                execution=first,
            )
        )
        await db_session.execute(
            text("SELECT set_config('app.durable_action_test_clock', :clock_value, true)"),
            {"clock_value": datetime(2035, 1, 1, 12, 1, tzinfo=UTC).isoformat()},
        )
        assert await pg_uow.durable_action.terminalize_action(
            action_id=action_id,
            owner_id=owner_id,
            fence=make_action_fence(1),
            opened_revision=make_session_revision(2),
            settlement=TerminalSettlement(
                action_id=action_id,
                revision=make_session_revision(2),
                generation=make_settlement_generation(2),
                selection_kind=RuntimeSelectionKind.EMPTY,
                selected_message_id=None,
                result={"status": "complete"},
            ),
        )
        assert not await pg_uow.workflow_execution_command.append_action_owned_execution(
            _action_owned_command(
                action_id=action_id,
                owner_id=owner_id,
                fence=make_action_fence(1),
                opened_revision=make_session_revision(2),
                lease_deadline=lease_deadline,
                write_epoch_id=epoch_id,
                execution=late,
            )
        )
        await pg_uow.commit()

    async with pg_uow:
        records, cursor = await pg_uow.workflow_execution_query.list_execution_logs(
            user_id,
            ExecutionLogQuery(session_id=session_id, limit=10),
        )
        assert [record.execution_id for record in records] == ["exec-before-terminal"]
        assert cursor is None

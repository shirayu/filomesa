"""Support data for real PostgreSQL runtime-write epoch tests."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Mapping
from typing import Any

from pydantic import BaseModel, ConfigDict, SecretStr
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from filomesa.domain.value_objects.identifiers import (
    ActionId,
    ExecutionId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    UserId,
    WorkflowId,
    WriteEpochId,
)
from filomesa.infrastructure.database import current_artifacts
from filomesa.infrastructure.database.current_artifacts import (
    revoke_operator_control_table_dml_sql,
)
from filomesa.infrastructure.database.runtime_write_contract import (
    RUNTIME_EPOCH_SETTING,
    runtime_write_epoch_from_token,
)
from filomesa.infrastructure.database.unit_of_work import RuntimeWriteUnitOfWork
from tests.factories import make_write_epoch_id
from tests.runtime_write_ownership_fixture import DatabaseIdentityExpectation, RuntimeCommandExpectation

CURRENT_TOKEN = "current-runtime-write-token-00000000000000000000"
WRONG_TOKEN = "wrong-runtime-write-token-0000000000000000000000"


class ProtectedOperation(BaseModel):
    model_config = ConfigDict(frozen=True)

    table: str
    operation: str
    statement: str
    parameters: Mapping[str, Any]

    def __init__(
        self,
        table: str,
        operation: str,
        statement: str,
        parameters: Mapping[str, Any],
    ):
        super().__init__(
            table=table,
            operation=operation,
            statement=statement,
            parameters=parameters,
        )


class RuntimeWriteEpochTestIds(BaseModel):
    """Typed identifiers seeded by the runtime-write epoch fixture.

    Frozen so a lookup typo is an attribute error instead of a KeyError at
    SQL execution time, and so `session` / `empty_session` cannot be silently
    swapped through an untyped string key.
    """

    model_config = ConfigDict(frozen=True)

    user: UserId
    session: SessionId
    empty_session: SessionId
    message: MessageId
    unselected_message: MessageId
    execution: ExecutionId
    workflow: WorkflowId
    action: ActionId


class InsertedRuntimeWriteEpochTestIds(BaseModel):
    """Typed identifiers for rows inserted by one protected operation attempt."""

    model_config = ConfigDict(frozen=True)

    session: SessionId
    message: MessageId
    action: ActionId
    execution: ExecutionId


async def assert_runtime_provider(
    *,
    issue_uow: Callable[[], RuntimeWriteUnitOfWork],
    expectation: RuntimeCommandExpectation,
    identity: DatabaseIdentityExpectation,
    expected_login: str,
    session_id: SessionId,
    title: str,
) -> None:
    """Verify one production runtime provider preserves its database identity."""
    uow = issue_uow()
    assert isinstance(uow, RuntimeWriteUnitOfWork)
    assert uow.issuer_id is expectation.issuer_id
    assert uow.command_registration.command_id is expectation.command_id
    assert uow.command_registration.database_role.value == expectation.database_role
    async with uow:
        assert uow.database_role_binding.session_user == expected_login
        assert uow.database_role_binding.current_user == identity.role_name
        assert uow.database_role_binding.database_role.value == identity.database_role
        session = await uow.chat_session_query.get_session_by_id(session_id)
        assert session is not None
        await uow.chat_session_command.update_session(session.model_copy(update={"title": title}))
        await uow.commit()


async def prepare_epoch_database(
    connection: AsyncConnection,
    *,
    user_id: UserId | None = None,
    epoch_token: str = CURRENT_TOKEN,
) -> tuple[WriteEpochId, RuntimeWriteEpochTestIds]:
    ids = RuntimeWriteEpochTestIds(
        user=uuid.uuid4(),
        session=uuid.uuid4(),
        empty_session=uuid.uuid4(),
        message=uuid.uuid4(),
        unselected_message=uuid.uuid4(),
        execution=uuid.uuid4().hex,
        workflow=uuid.uuid4(),
        action=uuid.uuid4(),
    )

    def apply_and_activate(sync_connection: Any) -> WriteEpochId:
        current_artifacts.install_current_database_artifacts(sync_connection)
        current_artifacts.configure_database_roles(sync_connection)
        # `configure_database_roles` grants operator broad control-table DML; the
        # narrowing step must be reasserted after it so this fixture cannot
        # silently re-widen the operator grant under test.
        for statement in revoke_operator_control_table_dml_sql():
            sync_connection.execute(text(statement))
        old_epoch_id: WriteEpochId = make_write_epoch_id(
            sync_connection.execute(text("SELECT id FROM runtime_write_epochs WHERE active")).scalar_one()
        )
        epoch = runtime_write_epoch_from_token(
            token=SecretStr(epoch_token),
            release_identity="integration-current",
            release_generation=2,
        )
        current_artifacts.activate_runtime_write_epoch(
            sync_connection,
            epoch=epoch,
            expected_active_epoch_id=old_epoch_id,
        )
        return epoch.write_epoch_id

    write_epoch_id: WriteEpochId = await connection.run_sync(apply_and_activate)
    if user_id is None:
        await connection.execute(
            text(
                """
                INSERT INTO users (
                    id, username, email, role, is_active, token_version, created_at
                )
                VALUES (
                    :user_id, :username, :email, 'USER', true, 0, now()
                )
                """
            ),
            {
                "user_id": ids.user,
                "username": f"epoch_{ids.user.hex}",
                "email": f"epoch_{ids.user.hex}@example.com",
            },
        )
    else:
        ids = ids.model_copy(update={"user": user_id})
    await connection.execute(
        text(f"SELECT set_config('{RUNTIME_EPOCH_SETTING}', :epoch_token, true)"),
        {"epoch_token": epoch_token},
    )
    await connection.execute(
        text(
            """
            INSERT INTO chat_sessions (
                id, user_id, title, created_at, last_activity, revision
            )
            VALUES
                (:session_id, :user_id, 'protected', now(), now(), 1),
                (:empty_session_id, :user_id, 'empty', now(), now(), 1)
            """
        ),
        {
            "session_id": ids.session,
            "empty_session_id": ids.empty_session,
            "user_id": ids.user,
        },
    )
    await connection.execute(
        text(
            """
            INSERT INTO chat_messages (
                id, session_id, user_id, role, parts, text_content, created_at
            )
            VALUES
                (:message_id, :session_id, :user_id, 'ASSISTANT', '[]'::jsonb, '', now()),
                (:unselected_message_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', now())
            """
        ),
        {
            "message_id": ids.message,
            "unselected_message_id": ids.unselected_message,
            "session_id": ids.session,
            "user_id": ids.user,
        },
    )
    await connection.execute(
        text(
            """
            INSERT INTO workflow_executions (
                execution_id, session_id, run_id, workflow_id, event_id, trigger,
                emission_index, status, started_at
            )
            VALUES (
                :execution_id, :session_id, 'run', :workflow_id, 'event',
                'CHAT_SESSION_OPENED', 0, 'STARTED', now()
            )
            """
        ),
        {
            "execution_id": ids.execution,
            "session_id": ids.session,
            "workflow_id": ids.workflow,
        },
    )
    await connection.execute(
        text(
            """
            INSERT INTO workflow_execution_steps (
                execution_id, step_index, step_id, step_type, control, started_at
            )
            VALUES (
                :execution_id, 0, 'step', 'SET_SYSTEM', 'CONTINUE', now()
            )
            """
        ),
        {"execution_id": ids.execution},
    )
    await connection.execute(
        text(
            """
            INSERT INTO chat_session_settlements (
                session_id, status, settled_revision, settlement_generation,
                selection_kind, selected_message_id, updated_at
            )
            VALUES (
                :session_id, 'settled', 1, 1, 'selected-leaf', :message_id, now()
            )
            """
        ),
        {"session_id": ids.session, "message_id": ids.message},
    )
    correlation_id: RequestCorrelationId = uuid.uuid4()
    await connection.execute(
        text(
            """
            INSERT INTO durable_chat_actions (
                id, request_correlation_id, session_id, user_id, kind, settlement_effect,
                target, target_digest, assistant_message_id, base_revision, opened_revision,
                fallback_selection_kind, fallback_message_id, state, claim_deadline,
                terminal_result, write_epoch_id, created_at, updated_at
            )
            VALUES (
                :action_id, :correlation_id, :session_id, :user_id, 'send',
                'history-blocking', '{}'::jsonb, :target_digest, :message_id, 1, 2,
                'selected-leaf', :message_id, 'closed', now(), '{}'::jsonb,
                :write_epoch_id, now(), now()
            )
            """
        ),
        {
            "action_id": ids.action,
            "correlation_id": correlation_id,
            "session_id": ids.session,
            "user_id": ids.user,
            "target_digest": "a" * 64,
            "message_id": ids.message,
            "write_epoch_id": write_epoch_id,
        },
    )
    return write_epoch_id, ids


def protected_operations(
    write_epoch_id: WriteEpochId,
    ids: RuntimeWriteEpochTestIds,
    expected_operations: frozenset[tuple[str, str]],
) -> tuple[ProtectedOperation, ...]:
    inserted = InsertedRuntimeWriteEpochTestIds(
        session=uuid.uuid4(),
        message=uuid.uuid4(),
        action=uuid.uuid4(),
        execution=uuid.uuid4().hex,
    )
    protected_correlation_id: RequestCorrelationId = uuid.uuid4()
    operations = (
        ProtectedOperation(
            "chat_sessions",
            "INSERT",
            """
            INSERT INTO chat_sessions (id, user_id, title, created_at, last_activity, revision)
            VALUES (:new_id, :user_id, 'insert', now(), now(), 1)
            """,
            {"new_id": inserted.session, "user_id": ids.user},
        ),
        ProtectedOperation(
            "chat_sessions",
            "UPDATE",
            "UPDATE chat_sessions SET title = 'updated' WHERE id = :row_id",
            {"row_id": ids.session},
        ),
        ProtectedOperation(
            "chat_sessions",
            "DELETE",
            "DELETE FROM chat_sessions WHERE id = :row_id",
            {"row_id": ids.session},
        ),
        ProtectedOperation(
            "chat_messages",
            "INSERT",
            """
            INSERT INTO chat_messages (
                id, session_id, user_id, role, parts, text_content, created_at
            )
            VALUES (:new_id, :session_id, :user_id, 'USER', '[]'::jsonb, '', now())
            """,
            {"new_id": inserted.message, "session_id": ids.session, "user_id": ids.user},
        ),
        ProtectedOperation(
            "chat_messages",
            "UPDATE",
            "UPDATE chat_messages SET text_content = 'updated' WHERE id = :row_id",
            {"row_id": ids.message},
        ),
        ProtectedOperation(
            "chat_messages",
            "DELETE",
            "DELETE FROM chat_messages WHERE id = :row_id",
            {"row_id": ids.unselected_message},
        ),
        ProtectedOperation(
            "workflow_executions",
            "INSERT",
            """
            INSERT INTO workflow_executions (
                execution_id, session_id, run_id, workflow_id, event_id, trigger,
                emission_index, status, started_at
            )
            VALUES (
                :new_id, :session_id, 'insert-run', :workflow_id, 'event',
                'CHAT_SESSION_OPENED', 0, 'STARTED', now()
            )
            """,
            {
                "new_id": inserted.execution,
                "session_id": ids.session,
                "workflow_id": ids.workflow,
            },
        ),
        ProtectedOperation(
            "workflow_executions",
            "UPDATE",
            "UPDATE workflow_executions SET run_id = 'updated' WHERE execution_id = :row_id",
            {"row_id": ids.execution},
        ),
        ProtectedOperation(
            "workflow_executions",
            "DELETE",
            "DELETE FROM workflow_executions WHERE execution_id = :row_id",
            {"row_id": ids.execution},
        ),
        ProtectedOperation(
            "workflow_execution_steps",
            "INSERT",
            """
            INSERT INTO workflow_execution_steps (
                execution_id, step_index, step_id, step_type, control, started_at
            )
            VALUES (:execution_id, 1, 'insert', 'SET_SYSTEM', 'CONTINUE', now())
            """,
            {"execution_id": ids.execution},
        ),
        ProtectedOperation(
            "workflow_execution_steps",
            "UPDATE",
            """
            UPDATE workflow_execution_steps
            SET step_id = 'updated'
            WHERE execution_id = :execution_id AND step_index = 0
            """,
            {"execution_id": ids.execution},
        ),
        ProtectedOperation(
            "workflow_execution_steps",
            "DELETE",
            "DELETE FROM workflow_execution_steps WHERE execution_id = :execution_id AND step_index = 0",
            {"execution_id": ids.execution},
        ),
        ProtectedOperation(
            "chat_session_settlements",
            "INSERT",
            """
            INSERT INTO chat_session_settlements (
                session_id, status, settled_revision, settlement_generation,
                selection_kind, selected_message_id, updated_at
            )
            VALUES (:session_id, 'settled', 1, 1, 'empty', NULL, now())
            """,
            {"session_id": ids.empty_session},
        ),
        ProtectedOperation(
            "chat_session_settlements",
            "UPDATE",
            """
            UPDATE chat_session_settlements
            SET settlement_generation = 2
            WHERE session_id = :session_id
            """,
            {"session_id": ids.session},
        ),
        ProtectedOperation(
            "chat_session_settlements",
            "DELETE",
            "DELETE FROM chat_session_settlements WHERE session_id = :session_id",
            {"session_id": ids.session},
        ),
        ProtectedOperation(
            "durable_chat_actions",
            "INSERT",
            """
            INSERT INTO durable_chat_actions (
                id, request_correlation_id, session_id, user_id, kind, settlement_effect,
                target, target_digest, assistant_message_id, base_revision, opened_revision,
                fallback_selection_kind, fallback_message_id, state, claim_deadline,
                terminal_result, write_epoch_id, created_at, updated_at
            )
            VALUES (
                :new_id, :correlation_id, :session_id, :user_id, 'send',
                'history-blocking', '{}'::jsonb, :target_digest, :message_id, 1, 2,
                'selected-leaf', :message_id, 'closed', now(), '{}'::jsonb,
                :write_epoch_id, now(), now()
            )
            """,
            {
                "new_id": inserted.action,
                "correlation_id": protected_correlation_id,
                "session_id": ids.session,
                "user_id": ids.user,
                "target_digest": "b" * 64,
                "message_id": ids.message,
                "write_epoch_id": write_epoch_id,
            },
        ),
        ProtectedOperation(
            "durable_chat_actions",
            "UPDATE",
            "UPDATE durable_chat_actions SET updated_at = now() WHERE id = :row_id",
            {"row_id": ids.action},
        ),
        ProtectedOperation(
            "durable_chat_actions",
            "DELETE",
            "DELETE FROM durable_chat_actions WHERE id = :row_id",
            {"row_id": ids.action},
        ),
    )
    assert {(item.table, item.operation) for item in operations} == expected_operations
    return operations


async def attempt_operation(
    connection: AsyncConnection,
    operation: ProtectedOperation,
    token: str,
) -> bool:
    transaction = await connection.begin()
    try:
        await connection.execute(
            text(f"SELECT set_config('{RUNTIME_EPOCH_SETTING}', :epoch_token, true)"),
            {"epoch_token": token},
        )
        await connection.execute(text(operation.statement), operation.parameters)
    except DBAPIError:
        await transaction.rollback()
        return False
    await transaction.rollback()
    return True

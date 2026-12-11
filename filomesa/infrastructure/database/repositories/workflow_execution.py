"""Workflow execution history repository implementation."""

from __future__ import annotations

import base64
import binascii
import json
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import and_, asc, desc, or_, select

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.errors.codes import (
    AuthErrorCode,
    ChatErrorCode,
    DatabaseErrorCode,
    ErrorCode,
    ExternalApiErrorCode,
    MediaErrorCode,
    ProviderErrorCode,
    ServerErrorCode,
    ValidationErrorCode,
)
from filomesa.domain.repositories.workflow_execution_command import (
    WorkflowExecutionCommandRepositoryInterface,
)
from filomesa.domain.repositories.workflow_execution_query import (
    WorkflowExecutionQueryRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.domain.value_objects.workflow_execution_history_models import (
    ActionOwnedWorkflowExecutionAppend,
    ExecutionId,
    ExecutionLogQuery,
    WorkflowExecutionCursor,
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.models import WorkflowExecution as InfraWorkflowExecution
from filomesa.infrastructure.database.models import WorkflowExecutionStep as InfraWorkflowExecutionStep
from filomesa.infrastructure.database.repositories.durable_action_admission import lock_session_for_owner
from filomesa.infrastructure.database.repositories.workflow_execution_append import (
    add_step_rows,
    append_action_owned_execution,
    build_execution_row,
    has_active_action_for_session,
    has_duplicate_natural_key,
)


class WorkflowExecutionRepositoryImpl(
    WorkflowExecutionQueryRepositoryInterface,
    WorkflowExecutionCommandRepositoryInterface,
):
    """SQLModel implementation for workflow execution history read/write operations."""

    def __init__(self, db_session: AsyncSession):
        self._db = db_session

    async def append_execution(
        self,
        user_id: UserId,
        execution_record: WorkflowExecutionRecord,
        step_records: list[WorkflowExecutionStepRecord],
    ) -> bool:
        """Append execution history for persisted sessions only.

        Duplicate appends by natural key are treated as idempotent no-op.
        """
        try:
            async with self._db.begin_nested():
                locked = await lock_session_for_owner(
                    self._db,
                    session_id=execution_record.session_id,
                    user_id=user_id,
                )
                if not locked:
                    if await _session_exists(self._db, execution_record.session_id):
                        raise ValueError("chat session does not belong to user")
                    return False
                if await has_active_action_for_session(self._db, execution_record.session_id):
                    return False
                self._db.add(build_execution_row(execution_record))
                add_step_rows(self._db, execution_record, step_records)
                await self._db.flush()
        except IntegrityError as exc:
            if await has_duplicate_natural_key(self._db, execution_record):
                return True
            raise exc
        return True

    async def append_action_owned_execution(
        self,
        command: ActionOwnedWorkflowExecutionAppend,
    ) -> bool:
        """Append execution history when the durable action proof is still current."""
        return await append_action_owned_execution(self._db, command)

    async def list_execution_logs(
        self,
        user_id: UserId,
        query: ExecutionLogQuery,
    ) -> tuple[list[WorkflowExecutionRecord], WorkflowExecutionCursor | None]:
        """List owner-scoped execution logs using keyset pagination."""
        limit = query.limit or PaginationSettings.DEFAULT_PAGE_SIZE
        execution_id_column = cast(ColumnElement[Any], InfraWorkflowExecution.execution_id)
        execution_session_id_column = cast(ColumnElement[Any], InfraWorkflowExecution.session_id)
        chat_session_id_column = cast(ColumnElement[Any], InfraChatSession.id)

        stmt = (
            select(InfraWorkflowExecution)
            .join(InfraChatSession, execution_session_id_column == chat_session_id_column)
            .where(InfraChatSession.user_id == user_id)
        )

        if query.session_id is not None:
            stmt = stmt.where(InfraWorkflowExecution.session_id == query.session_id)
        if query.run_id is not None:
            stmt = stmt.where(InfraWorkflowExecution.run_id == query.run_id)
        if query.workflow_id is not None:
            stmt = stmt.where(InfraWorkflowExecution.workflow_id == query.workflow_id)
        if query.trigger is not None:
            stmt = stmt.where(InfraWorkflowExecution.trigger == query.trigger)
        if query.emission_index is not None:
            stmt = stmt.where(InfraWorkflowExecution.emission_index == query.emission_index)
        if query.status is not None:
            stmt = stmt.where(InfraWorkflowExecution.status == query.status)

        if query.cursor is not None:
            # lint: primitive-type-exempt - transport boundary representation
            cursor_started_at, cursor_execution_id = _decode_cursor(query.cursor)
            stmt = stmt.where(
                or_(
                    InfraWorkflowExecution.started_at < cursor_started_at,
                    and_(
                        InfraWorkflowExecution.started_at == cursor_started_at,
                        execution_id_column < cursor_execution_id,
                    ),
                )
            )

        stmt = stmt.order_by(desc(InfraWorkflowExecution.started_at), desc(InfraWorkflowExecution.execution_id)).limit(
            limit + 1
        )
        result = await self._db.execute(stmt)
        rows = result.scalars().all()

        has_next = len(rows) > limit
        selected_rows = rows[:limit]
        records = [self._to_execution_record(row) for row in selected_rows]
        next_cursor = (
            _encode_cursor(selected_rows[-1].started_at, selected_rows[-1].execution_id)
            if has_next and selected_rows
            else None
        )
        return records, next_cursor

    async def list_step_records(
        self,
        user_id: UserId,
        execution_ids: list[ExecutionId],
    ) -> list[WorkflowExecutionStepRecord]:
        """Load child step records for selected execution IDs owned by the user."""
        if not execution_ids:
            return []

        step_execution_id_column = cast(ColumnElement[Any], InfraWorkflowExecutionStep.execution_id)
        execution_id_column = cast(ColumnElement[Any], InfraWorkflowExecution.execution_id)
        execution_session_id_column = cast(ColumnElement[Any], InfraWorkflowExecution.session_id)
        chat_session_id_column = cast(ColumnElement[Any], InfraChatSession.id)
        stmt = (
            select(InfraWorkflowExecutionStep)
            .join(InfraWorkflowExecution, execution_id_column == step_execution_id_column)
            .join(InfraChatSession, execution_session_id_column == chat_session_id_column)
            .where(
                step_execution_id_column.in_(execution_ids),
                InfraChatSession.user_id == user_id,
            )
            .order_by(asc(InfraWorkflowExecutionStep.execution_id), asc(InfraWorkflowExecutionStep.step_index))
        )
        result = await self._db.execute(stmt)
        rows = result.scalars().all()
        return [self._to_step_record(row) for row in rows]

    @staticmethod
    def _to_execution_record(row: InfraWorkflowExecution) -> WorkflowExecutionRecord:
        return WorkflowExecutionRecord(
            execution_id=row.execution_id,
            session_id=row.session_id,
            run_id=row.run_id,
            workflow_id=row.workflow_id,
            event_id=row.event_id,
            trigger=row.trigger,
            emission_index=row.emission_index,
            status=row.status,
            started_at=row.started_at,
            ended_at=row.ended_at,
            error_code=_parse_error_code(row.error_code),
            summary=row.summary,
        )

    @staticmethod
    def _to_step_record(row: InfraWorkflowExecutionStep) -> WorkflowExecutionStepRecord:
        return WorkflowExecutionStepRecord(
            execution_id=row.execution_id,
            step_index=row.step_index,
            step_id=row.step_id,
            step_type=row.step_type,
            control=row.control,
            started_at=row.started_at,
            ended_at=row.ended_at,
            error_code=_parse_error_code(row.error_code),
        )


def _encode_cursor(started_at: datetime, execution_id: ExecutionId) -> WorkflowExecutionCursor:
    payload = {"started_at": started_at.isoformat(), "execution_id": execution_id}
    encoded = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("utf-8")
    return encoded


def _decode_cursor(cursor: WorkflowExecutionCursor) -> tuple[datetime, ExecutionId]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("utf-8"))
        payload_raw = json.loads(raw.decode("utf-8"))
        if not isinstance(payload_raw, dict):
            raise ValueError("cursor payload must be an object")
        payload = cast(dict[str, Any], payload_raw)
        started_at = datetime.fromisoformat(str(payload["started_at"]))
        if started_at.tzinfo is None or started_at.utcoffset() != timedelta(0):
            raise ValueError("started_at must be timezone-aware UTC")
        started_at = started_at.astimezone(UTC)
        execution_id = str(payload["execution_id"])
    except (binascii.Error, ValueError, TypeError, KeyError, json.JSONDecodeError) as exc:
        raise ValueError("invalid workflow execution cursor") from exc
    return started_at, execution_id


def _parse_error_code(persisted_code: ErrorCode | str | None) -> ErrorCode | None:
    if persisted_code is None:
        return None
    for error_enum in (
        AuthErrorCode,
        ChatErrorCode,
        DatabaseErrorCode,
        ExternalApiErrorCode,
        MediaErrorCode,
        ProviderErrorCode,
        ValidationErrorCode,
        ServerErrorCode,
    ):
        try:
            return error_enum(persisted_code)
        except ValueError:
            continue
    return None


async def _session_exists(db_session: AsyncSession, session_id: SessionId) -> bool:
    stmt = select(InfraChatSession.id).where(InfraChatSession.id == session_id)
    result = await db_session.execute(stmt)
    return result.scalar_one_or_none() is not None

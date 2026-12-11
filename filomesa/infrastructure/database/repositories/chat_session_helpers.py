from datetime import UTC, datetime
from typing import Any, cast

from sqlalchemy import delete, exists, func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import select

from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState
from filomesa.domain.value_objects.identifiers import ActionId, SessionId, SessionRevision, UserId
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.models import WorkflowExecution as InfraWorkflowExecution
from filomesa.infrastructure.database.models import WorkflowExecutionStep as InfraWorkflowExecutionStep


def extract_models(models_concat: str | None) -> list[str] | None:
    """Convert aggregated model names into a unique list preserving order."""
    if not models_concat:
        return None

    deduplicated: list[str] = []
    for model in models_concat.split(","):
        if model and model not in deduplicated:
            deduplicated.append(model)
    return deduplicated or None


def convert_session_to_domain_entity(infra_session: InfraChatSession) -> DomainChatSession:
    """Convert infrastructure session model to domain entity."""
    if infra_session.id is None:
        raise ValueError("Session ID cannot be None")

    metadata_dict = infra_session.session_metadata
    metadata = ChatSessionMetadata(**metadata_dict) if metadata_dict else None
    return DomainChatSession(
        id=infra_session.id,
        user_id=infra_session.user_id,
        title=infra_session.title,
        created_at=infra_session.created_at,
        last_activity=infra_session.last_activity,
        revision=infra_session.revision,
        metadata=metadata,
        import_source_hash=infra_session.import_source_hash,
    )


async def delete_session_messages_and_history(db_session: AsyncSession, session_id: SessionId) -> None:
    """Delete message and workflow child rows owned by a chat session."""
    await delete_execution_history_for_session(db_session, session_id)
    await delete_session_runtime_rows(db_session, session_id)
    await db_session.execute(
        delete(InfraChatMessage).where(cast(ColumnElement[bool], InfraChatMessage.session_id == session_id))
    )


async def delete_user_sessions_and_history(db_session: AsyncSession, user_id: UserId) -> None:
    """Delete all session-owned rows before deleting their owning user."""
    sessions_result = await db_session.execute(select(InfraChatSession.id).where(InfraChatSession.user_id == user_id))
    for session_id in sessions_result.scalars().all():
        if session_id is not None:
            await lock_session_runtime_delete_cascade(db_session, session_id)
            await delete_session_messages_and_history(db_session, session_id)


async def delete_session_runtime_rows(db_session: AsyncSession, session_id: SessionId) -> None:
    """Delete runtime rows whose payload can reference session messages."""
    await db_session.execute(
        delete(ChatSessionSettlementModel).where(
            cast(ColumnElement[Any], ChatSessionSettlementModel.session_id) == session_id
        )
    )
    await db_session.execute(
        delete(DurableChatActionModel).where(cast(ColumnElement[Any], DurableChatActionModel.session_id) == session_id)
    )
    await db_session.flush()


async def lock_session_runtime_delete_cascade(db_session: AsyncSession, session_id: SessionId) -> None:
    """Lock durable runtime rows before an owner-scoped session delete cascade."""
    action_stmt = (
        select(DurableChatActionModel)
        .where(cast(ColumnElement[Any], DurableChatActionModel.session_id) == session_id)
        .with_for_update()
    )
    await db_session.execute(action_stmt)
    settlement_stmt = (
        select(ChatSessionSettlementModel)
        .where(cast(ColumnElement[Any], ChatSessionSettlementModel.session_id) == session_id)
        .with_for_update()
    )
    await db_session.execute(settlement_stmt)


async def claim_session_delete_for_user(
    db_session: AsyncSession,
    *,
    user_id: UserId,
    session_id: SessionId,
    expected_revision: SessionRevision,
) -> InfraChatSession | None:
    """Claim deletion only when every active action carries the current epoch."""
    action_session_column = cast(ColumnElement[Any], DurableChatActionModel.session_id)
    action_state = cast(ColumnElement[Any], DurableChatActionModel.state)
    action_write_epoch_column = cast(ColumnElement[Any], DurableChatActionModel.write_epoch_id)
    active_action_with_wrong_epoch = exists().where(
        action_session_column == session_id,
        action_state.in_(
            (
                DurableActionState.OPEN,
                DurableActionState.CLAIMED,
                DurableActionState.STOP_REQUESTED,
            )
        ),
        action_write_epoch_column != func.current_runtime_write_epoch_id(),
    )
    stmt = (
        update(InfraChatSession)
        .where(
            cast(ColumnElement[bool], InfraChatSession.id == session_id),
            cast(ColumnElement[bool], InfraChatSession.user_id == user_id),
            cast(ColumnElement[bool], InfraChatSession.revision == expected_revision),
            ~active_action_with_wrong_epoch,
        )
        .values(revision=expected_revision + 1)
        .returning(InfraChatSession)
    )
    result = await db_session.execute(stmt)
    return result.scalar_one_or_none()


async def update_session_snapshot_for_user(
    db_session: AsyncSession,
    *,
    user_id: UserId,
    session_id: SessionId,
    expected_revision: SessionRevision,
    title: str | None,
    last_activity: datetime,
    session_metadata: dict[str, Any] | None,
) -> InfraChatSession | None:
    """Persist a full owner-scoped session snapshot and advance its revision."""
    return await _update_session_revision_for_user(
        db_session,
        user_id=user_id,
        session_id=session_id,
        expected_revision=expected_revision,
        values={
            "title": title,
            "last_activity": last_activity,
            "session_metadata": session_metadata,
        },
    )


async def bump_session_activity_for_user(
    db_session: AsyncSession,
    *,
    user_id: UserId,
    session_id: SessionId,
    expected_revision: SessionRevision,
) -> InfraChatSession | None:
    """Advance an owner-scoped session revision after a message graph mutation."""
    return await _update_session_revision_for_user(
        db_session,
        user_id=user_id,
        session_id=session_id,
        expected_revision=expected_revision,
        values={"last_activity": datetime.now(UTC)},
    )


async def bump_session_activity_for_durable_action(
    db_session: AsyncSession,
    *,
    user_id: UserId,
    session_id: SessionId,
    expected_revision: SessionRevision,
    action_id: ActionId,
) -> InfraChatSession | None:
    """Advance a session revision for a matching active durable action-owned mutation."""
    matching_action_exists = exists().where(
        cast(ColumnElement[Any], DurableChatActionModel.id) == action_id,
        cast(ColumnElement[Any], DurableChatActionModel.session_id) == session_id,
        cast(ColumnElement[Any], DurableChatActionModel.user_id) == user_id,
        cast(ColumnElement[Any], DurableChatActionModel.opened_revision) == expected_revision,
        cast(ColumnElement[Any], DurableChatActionModel.state).in_(
            (
                DurableActionState.CLAIMED,
                DurableActionState.STOP_REQUESTED,
            )
        ),
    )
    stmt = (
        update(InfraChatSession)
        .where(
            cast(ColumnElement[bool], InfraChatSession.id == session_id),
            cast(ColumnElement[bool], InfraChatSession.user_id == user_id),
            cast(ColumnElement[bool], InfraChatSession.revision == expected_revision),
            matching_action_exists,
        )
        .values(last_activity=datetime.now(UTC), revision=expected_revision + 1)
        .returning(InfraChatSession)
    )
    result = await db_session.execute(stmt)
    return result.scalar_one_or_none()


async def _update_session_revision_for_user(
    db_session: AsyncSession,
    *,
    user_id: UserId,
    session_id: SessionId,
    expected_revision: SessionRevision,
    values: dict[str, Any],
) -> InfraChatSession | None:
    """Apply an owner-scoped conditional session update and advance its revision."""
    active_action_exists = exists().where(
        cast(ColumnElement[Any], DurableChatActionModel.session_id) == session_id,
        cast(ColumnElement[Any], DurableChatActionModel.state).in_(
            (
                DurableActionState.OPEN,
                DurableActionState.CLAIMED,
                DurableActionState.STOP_REQUESTED,
            )
        ),
    )
    stmt = (
        update(InfraChatSession)
        .where(
            cast(ColumnElement[bool], InfraChatSession.id == session_id),
            cast(ColumnElement[bool], InfraChatSession.user_id == user_id),
            cast(ColumnElement[bool], InfraChatSession.revision == expected_revision),
            ~active_action_exists,
        )
        .values(**values, revision=expected_revision + 1)
        .returning(InfraChatSession)
    )
    result = await db_session.execute(stmt)
    return result.scalar_one_or_none()


async def delete_execution_history_for_session(db_session: AsyncSession, session_id: SessionId) -> None:
    """Delete workflow execution history records for a session with two bulk statements."""
    execution_ids_for_session = select(InfraWorkflowExecution.execution_id).where(
        cast(ColumnElement[bool], InfraWorkflowExecution.session_id == session_id)
    )
    await db_session.execute(
        delete(InfraWorkflowExecutionStep).where(
            cast(ColumnElement[Any], InfraWorkflowExecutionStep.execution_id).in_(execution_ids_for_session)
        )
    )
    await db_session.execute(
        delete(InfraWorkflowExecution).where(cast(ColumnElement[bool], InfraWorkflowExecution.session_id == session_id))
    )

"""Admission helpers for durable action repository commands."""

from typing import Any, cast

from sqlalchemy import func, null, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_state import (
    DURABLE_ACTION_CLAIM_WINDOW,
    DurableActionRecord,
    NewDurableAction,
)
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState, RuntimeHistoryStatus
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.repositories.durable_action_clock import lifecycle_clock
from filomesa.infrastructure.database.repositories.durable_action_conversion import (
    action_values,
    affected_rows,
    to_action_record,
)
from filomesa.infrastructure.database.repositories.runtime_write_epoch import get_active_write_epoch_id

_SESSION_ID = cast(Any, InfraChatSession.id)
_SESSION_USER_ID = cast(Any, InfraChatSession.user_id)
_SESSION_REVISION = cast(Any, InfraChatSession.revision)
_SETTLEMENT_SESSION_ID = cast(Any, ChatSessionSettlementModel.session_id)
_SETTLEMENT_STATUS = cast(Any, ChatSessionSettlementModel.status)
_SETTLEMENT_REVISION = cast(Any, ChatSessionSettlementModel.settled_revision)


async def lock_session_for_action_open(session: AsyncSession, action: NewDurableAction) -> bool:
    """Lock the aggregate at the exact revision the durable open will expose."""
    result = await session.execute(
        select(InfraChatSession)
        .where(
            _SESSION_ID == action.session_id,
            _SESSION_USER_ID == action.user_id,
            _SESSION_REVISION == action.opened_revision,
        )
        .with_for_update()
    )
    return result.scalar_one_or_none() is not None


async def lock_session_for_owner(session: AsyncSession, *, session_id: SessionId, user_id: UserId) -> bool:
    """Lock the owner-scoped session aggregate before a protected write decision."""
    result = await session.execute(
        select(InfraChatSession)
        .where(
            _SESSION_ID == session_id,
            _SESSION_USER_ID == user_id,
        )
        .with_for_update()
    )
    return result.scalar_one_or_none() is not None


async def lock_session_by_id(session: AsyncSession, *, session_id: SessionId) -> bool:
    """Lock the session aggregate before action-owned protected commands."""
    result = await session.execute(
        select(InfraChatSession)
        .where(
            _SESSION_ID == session_id,
        )
        .with_for_update()
    )
    return result.scalar_one_or_none() is not None


async def open_durable_action(session: AsyncSession, action: NewDurableAction) -> DurableActionRecord | None:
    """Admit a new durable action and reopen its session settlement atomically."""
    if not await lock_session_for_action_open(session, action):
        return None
    values = action_values(action)
    values["state"] = DurableActionState.OPEN
    values["claim_deadline"] = lifecycle_clock() + DURABLE_ACTION_CLAIM_WINDOW
    values["write_epoch_id"] = await get_active_write_epoch_id(session)
    values["terminal_result"] = null()
    result = await session.execute(
        insert(DurableChatActionModel)
        .values(**values, created_at=func.now(), updated_at=func.now())
        .on_conflict_do_nothing()
        .returning(DurableChatActionModel)
    )
    model = result.scalar_one_or_none()
    if model is None:
        return None
    settlement_result = await session.execute(
        update(ChatSessionSettlementModel)
        .where(
            _SETTLEMENT_SESSION_ID == action.session_id,
            _SETTLEMENT_STATUS == RuntimeHistoryStatus.SETTLED,
            _SETTLEMENT_REVISION == action.base_revision,
        )
        .values(
            status=RuntimeHistoryStatus.UNSETTLED,
            settled_revision=None,
            selection_kind=None,
            selected_message_id=None,
            settled_action_id=None,
            updated_at=func.now(),
        )
    )
    if affected_rows(settlement_result) != 1:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Durable action settlement admission failed",
        )
    return to_action_record(model)

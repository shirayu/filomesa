"""Atomic durable action and session settlement persistence."""

from typing import Any, cast

from sqlalchemy import exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_state import TerminalSettlement
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionState,
    RuntimeHistoryStatus,
)
from filomesa.domain.value_objects.identifiers import ActionId, SessionId
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)
from filomesa.infrastructure.database.repositories.durable_action_admission import lock_session_by_id
from filomesa.infrastructure.database.repositories.durable_action_conversion import (
    affected_rows,
)

_ACTION_ID = cast(Any, DurableChatActionModel.id)
_ACTION_SESSION_ID = cast(Any, DurableChatActionModel.session_id)
_SETTLEMENT_SESSION_ID = cast(Any, ChatSessionSettlementModel.session_id)
_SETTLEMENT_STATUS = cast(Any, ChatSessionSettlementModel.status)
_SETTLEMENT_GENERATION = cast(Any, ChatSessionSettlementModel.settlement_generation)


async def finish_durable_action_after_session_lock(
    *,
    session: AsyncSession,
    action_id: ActionId,
    condition: Any,
    state: DurableActionState,
    settlement: TerminalSettlement,
) -> bool:
    if settlement.action_id != action_id:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Durable terminal settlement action ID does not match the command action ID",
        )
    session_id = await _get_action_session_id(session, action_id)
    if session_id is None:
        return False
    if not await lock_session_by_id(session, session_id=session_id):
        return False
    return await finish_durable_action(
        session=session,
        action_id=action_id,
        condition=condition,
        state=state,
        settlement=settlement,
    )


async def _get_action_session_id(session: AsyncSession, action_id: ActionId) -> SessionId | None:
    result = await session.execute(select(_ACTION_SESSION_ID).where(_ACTION_ID == action_id).limit(1))
    return result.scalar_one_or_none()


async def finish_durable_action(
    *,
    session: AsyncSession,
    action_id: ActionId,
    condition: Any,
    state: DurableActionState,
    settlement: TerminalSettlement,
) -> bool:
    if settlement.action_id != action_id:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Durable terminal settlement action ID does not match the command action ID",
        )
    previous_generation = settlement.generation - 1
    result = await session.execute(
        update(DurableChatActionModel)
        .where(
            condition,
            exists(
                select(1).where(
                    _SETTLEMENT_SESSION_ID == _ACTION_SESSION_ID,
                    _SETTLEMENT_STATUS == RuntimeHistoryStatus.UNSETTLED,
                    _SETTLEMENT_GENERATION == previous_generation,
                )
            ),
        )
        .values(
            state=state,
            terminal_result=settlement.result,
            updated_at=func.now(),
        )
        .returning(_ACTION_SESSION_ID)
    )
    session_id = result.scalar_one_or_none()
    if session_id is None:
        return False
    settlement_result = await session.execute(
        update(ChatSessionSettlementModel)
        .where(
            _SETTLEMENT_SESSION_ID == session_id,
            _SETTLEMENT_STATUS == RuntimeHistoryStatus.UNSETTLED,
            _SETTLEMENT_GENERATION == previous_generation,
        )
        .values(
            status=RuntimeHistoryStatus.SETTLED,
            settled_revision=settlement.revision,
            settlement_generation=settlement.generation,
            selection_kind=settlement.selection_kind,
            selected_message_id=settlement.selected_message_id,
            settled_action_id=action_id,
            updated_at=func.now(),
        )
    )
    if affected_rows(settlement_result) != 1:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Durable terminal settlement failed",
        )
    return True

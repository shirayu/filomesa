"""Query for durable actions the mandatory startup recovery sweep must recover."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState
from filomesa.infrastructure.database.durable_runtime_models import DurableChatActionModel
from filomesa.infrastructure.database.repositories.durable_action_conversion import to_action_record

_ACTION_ID = cast(Any, DurableChatActionModel.id)
_ACTION_STATE = cast(Any, DurableChatActionModel.state)
_ACTION_CLAIM_DEADLINE = cast(Any, DurableChatActionModel.claim_deadline)
_ACTION_LEASE_DEADLINE = cast(Any, DurableChatActionModel.lease_deadline)
_ACTION_WRITE_EPOCH_ID = cast(Any, DurableChatActionModel.write_epoch_id)


async def list_recoverable_actions(session: AsyncSession, *, now: datetime) -> Sequence[DurableActionRecord]:
    """List actions whose claim or lease window has already lapsed.

    Backs `DurableActionRecoveryQueryRepositoryInterface`, exposed through the
    unit of work as `durable_action_recovery`, separately from the larger
    `DurableActionRepositoryInterface` lifecycle surface.
    """
    result = await session.execute(
        select(DurableChatActionModel)
        .where(
            _ACTION_WRITE_EPOCH_ID == func.current_runtime_write_epoch_id(),
            or_(
                and_(
                    _ACTION_STATE == DurableActionState.OPEN,
                    _ACTION_CLAIM_DEADLINE <= now,
                ),
                and_(
                    _ACTION_STATE.in_((DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)),
                    _ACTION_LEASE_DEADLINE <= now,
                ),
            ),
        )
        .order_by(_ACTION_ID)
    )
    return [to_action_record(model) for model in result.scalars().all()]

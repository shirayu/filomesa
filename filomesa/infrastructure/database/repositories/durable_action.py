"""SQLAlchemy durable action lifecycle repository."""

from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.durable_action_repository import DurableActionRepositoryInterface
from filomesa.domain.value_objects.durable_action_state import (
    DURABLE_ACTION_LEASE_WINDOW,
    DurableActionCorrelation,
    DurableActionRecord,
    NewDurableAction,
    SessionSettlementRecord,
    TerminalSettlement,
)
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
    MessageId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.infrastructure.database.durable_runtime_models import (
    ChatSessionSettlementModel,
    DurableChatActionModel,
)
from filomesa.infrastructure.database.repositories.durable_action_admission import open_durable_action
from filomesa.infrastructure.database.repositories.durable_action_clock import lifecycle_clock
from filomesa.infrastructure.database.repositories.durable_action_conversion import (
    affected_rows,
    to_action_record,
    to_settlement_record,
)
from filomesa.infrastructure.database.repositories.durable_action_recovery_query import (
    list_recoverable_actions as _list_recoverable_actions,
)
from filomesa.infrastructure.database.repositories.durable_action_settlement import (
    finish_durable_action_after_session_lock,
)

_ACTIVE_STATES = (DurableActionState.OPEN, DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)
_ACTION_ID = cast(Any, DurableChatActionModel.id)
_ACTION_SESSION_ID = cast(Any, DurableChatActionModel.session_id)
_ACTION_USER_ID = cast(Any, DurableChatActionModel.user_id)
_ACTION_REQUEST_CORRELATION_ID = cast(Any, DurableChatActionModel.request_correlation_id)
_ACTION_STATE = cast(Any, DurableChatActionModel.state)
_ACTION_CLAIM_DEADLINE = cast(Any, DurableChatActionModel.claim_deadline)
_ACTION_CLAIM_OWNER_ID = cast(Any, DurableChatActionModel.claim_owner_id)
_ACTION_FENCE = cast(Any, DurableChatActionModel.fence)
_ACTION_LEASE_DEADLINE = cast(Any, DurableChatActionModel.lease_deadline)
_ACTION_STOP_REQUESTED_AT = cast(Any, DurableChatActionModel.stop_requested_at)
_ACTION_ASSISTANT_MESSAGE_ID = cast(Any, DurableChatActionModel.assistant_message_id)
_ACTION_OPENED_REVISION = cast(Any, DurableChatActionModel.opened_revision)
_ACTION_TERMINAL_RESULT = cast(Any, DurableChatActionModel.terminal_result)
_ACTION_WRITE_EPOCH_ID = cast(Any, DurableChatActionModel.write_epoch_id)


class DurableActionRepositoryImpl(DurableActionRepositoryInterface):
    """Own conditional lifecycle commands and atomic settlement writes."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_db_now(self) -> datetime:
        return (await self._session.execute(select(func.now()))).scalar_one()

    async def get_action(
        self,
        identity: ActionId | DurableActionCorrelation,
    ) -> DurableActionRecord | None:
        if not isinstance(identity, DurableActionCorrelation):
            model = await self._session.get(DurableChatActionModel, identity)
            return to_action_record(model) if model is not None else None
        result = await self._session.execute(
            select(DurableChatActionModel).where(
                _ACTION_USER_ID == identity.user_id,
                _ACTION_REQUEST_CORRELATION_ID == identity.request_correlation_id,
            )
        )
        model = result.scalar_one_or_none()
        return to_action_record(model) if model is not None else None

    async def get_active_action(self, session_id: SessionId) -> DurableActionRecord | None:
        result = await self._session.execute(
            select(DurableChatActionModel).where(
                _ACTION_SESSION_ID == session_id,
                _ACTION_STATE.in_(_ACTIVE_STATES),
            )
        )
        model = result.scalar_one_or_none()
        return to_action_record(model) if model is not None else None

    async def get_owner_scoped_terminal_action(
        self,
        *,
        session_id: SessionId,
        action_id: ActionId,
    ) -> DurableActionRecord:
        result = await self._session.execute(
            select(DurableChatActionModel).where(
                _ACTION_ID == action_id,
                _ACTION_SESSION_ID == session_id,
            )
        )
        model = result.scalar_one_or_none()
        if (
            model is None
            or model.state not in (DurableActionState.CLOSED, DurableActionState.EXPIRED)
            or model.terminal_result is None
        ):
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "Settlement header cause action is not an owner-scoped terminal action",
            )
        return to_action_record(model)

    async def list_recoverable_actions(
        self,
        *,
        now: datetime,
    ) -> Sequence[DurableActionRecord]:
        """List actions whose claim or lease window has already lapsed.

        Backs `DurableActionRecoveryQueryRepositoryInterface`, exposed through
        the unit of work as `durable_action_recovery`, separately from the
        larger `DurableActionRepositoryInterface` lifecycle surface.
        """
        return await _list_recoverable_actions(self._session, now=now)

    async def get_settlement(self, session_id: SessionId) -> SessionSettlementRecord | None:
        model = await self._session.get(ChatSessionSettlementModel, session_id)
        return to_settlement_record(model) if model is not None else None

    async def open_action(self, action: NewDurableAction) -> DurableActionRecord | None:
        return await open_durable_action(self._session, action)

    async def claim_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
    ) -> DurableActionRecord | None:
        result = await self._session.execute(
            update(DurableChatActionModel)
            .where(
                _ACTION_ID == action_id,
                _ACTION_STATE == DurableActionState.OPEN,
                _ACTION_CLAIM_DEADLINE > lifecycle_clock(),
                _ACTION_WRITE_EPOCH_ID == func.current_runtime_write_epoch_id(),
            )
            .values(
                state=DurableActionState.CLAIMED,
                claim_owner_id=owner_id,
                fence=func.coalesce(_ACTION_FENCE, 0) + 1,
                lease_deadline=lifecycle_clock() + DURABLE_ACTION_LEASE_WINDOW,
                updated_at=lifecycle_clock(),
            )
            .returning(DurableChatActionModel)
        )
        model = result.scalar_one_or_none()
        return to_action_record(model) if model is not None else None

    async def renew_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
        fence: ActionFence,
    ) -> bool:
        result = await self._session.execute(
            update(DurableChatActionModel)
            .where(
                _ACTION_ID == action_id,
                _ACTION_STATE.in_((DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)),
                _ACTION_CLAIM_OWNER_ID == owner_id,
                _ACTION_FENCE == fence,
                _ACTION_LEASE_DEADLINE > lifecycle_clock(),
                _ACTION_WRITE_EPOCH_ID == func.current_runtime_write_epoch_id(),
            )
            .values(
                lease_deadline=lifecycle_clock() + DURABLE_ACTION_LEASE_WINDOW,
                updated_at=lifecycle_clock(),
            )
        )
        return affected_rows(result) == 1

    async def request_stop(
        self,
        *,
        action_id: ActionId,
        session_id: SessionId,
        user_id: UserId,
        assistant_message_id: MessageId,
    ) -> DurableActionRecord | None:
        result = await self._session.execute(
            update(DurableChatActionModel)
            .where(
                _ACTION_ID == action_id,
                _ACTION_SESSION_ID == session_id,
                _ACTION_USER_ID == user_id,
                _ACTION_ASSISTANT_MESSAGE_ID == assistant_message_id,
                _ACTION_STATE.in_((DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)),
                _ACTION_LEASE_DEADLINE > lifecycle_clock(),
                _ACTION_WRITE_EPOCH_ID == func.current_runtime_write_epoch_id(),
            )
            .values(
                state=DurableActionState.STOP_REQUESTED,
                stop_requested_at=case(
                    (
                        _ACTION_STOP_REQUESTED_AT.is_(None),
                        lifecycle_clock(),
                    ),
                    else_=_ACTION_STOP_REQUESTED_AT,
                ),
                updated_at=lifecycle_clock(),
            )
            .returning(DurableChatActionModel)
        )
        model = result.scalar_one_or_none()
        return to_action_record(model) if model is not None else None

    async def terminalize_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
        fence: ActionFence,
        opened_revision: SessionRevision,
        settlement: TerminalSettlement,
    ) -> bool:
        condition = and_(
            _ACTION_ID == action_id,
            _ACTION_STATE.in_((DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)),
            _ACTION_CLAIM_OWNER_ID == owner_id,
            _ACTION_FENCE == fence,
            _ACTION_OPENED_REVISION == opened_revision,
            _ACTION_LEASE_DEADLINE > lifecycle_clock(),
            _ACTION_WRITE_EPOCH_ID == func.current_runtime_write_epoch_id(),
        )
        return await finish_durable_action_after_session_lock(
            session=self._session,
            action_id=action_id,
            condition=condition,
            state=DurableActionState.CLOSED,
            settlement=settlement,
        )

    async def expire_action(
        self,
        *,
        action_id: ActionId,
        settlement: TerminalSettlement,
    ) -> bool:
        condition = and_(
            _ACTION_ID == action_id,
            or_(
                and_(
                    _ACTION_STATE == DurableActionState.OPEN,
                    _ACTION_CLAIM_DEADLINE <= lifecycle_clock(),
                    _ACTION_WRITE_EPOCH_ID == func.current_runtime_write_epoch_id(),
                ),
                and_(
                    _ACTION_STATE.in_((DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)),
                    _ACTION_LEASE_DEADLINE <= lifecycle_clock(),
                    _ACTION_WRITE_EPOCH_ID == func.current_runtime_write_epoch_id(),
                ),
            ),
        )
        return await finish_durable_action_after_session_lock(
            session=self._session,
            action_id=action_id,
            condition=condition,
            state=DurableActionState.EXPIRED,
            settlement=settlement,
        )

"""In-memory durable action repository for unit tests."""

from collections.abc import Sequence
from datetime import UTC, datetime

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_action_state import (
    DURABLE_ACTION_CLAIM_WINDOW,
    DURABLE_ACTION_LEASE_WINDOW,
    DurableActionCorrelation,
    DurableActionRecord,
    NewDurableAction,
    SessionSettlementRecord,
    TerminalSettlement,
)
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionState, RuntimeHistoryStatus
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
    MessageId,
    SessionId,
    SessionRevision,
    UserId,
)
from tests.factories import (
    make_action_fence,
)


class StubDurableActionRepository:
    def __init__(self) -> None:
        self.actions: dict[ActionId, DurableActionRecord] = {}
        self.settlements: dict[SessionId, SessionSettlementRecord] = {}
        self.db_now = datetime.now(UTC)

    async def get_db_now(self) -> datetime:
        return self.db_now

    async def get_action(
        self,
        identity: ActionId | DurableActionCorrelation,
    ) -> DurableActionRecord | None:
        if not isinstance(identity, DurableActionCorrelation):
            return self.actions.get(identity)
        return next(
            (
                action
                for action in self.actions.values()
                if action.user_id == identity.user_id
                and action.request_correlation_id == identity.request_correlation_id
            ),
            None,
        )

    async def get_active_action(self, session_id: SessionId) -> DurableActionRecord | None:
        return next(
            (
                action
                for action in self.actions.values()
                if action.session_id == session_id
                and action.state
                in (
                    DurableActionState.OPEN,
                    DurableActionState.CLAIMED,
                    DurableActionState.STOP_REQUESTED,
                )
            ),
            None,
        )

    async def get_owner_scoped_terminal_action(
        self,
        *,
        session_id: SessionId,
        action_id: ActionId,
    ) -> DurableActionRecord:
        action = self.actions.get(action_id)
        if (
            action is None
            or action.session_id != session_id
            or action.state not in (DurableActionState.CLOSED, DurableActionState.EXPIRED)
            or action.terminal_result is None
        ):
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "Settlement header cause action is not an owner-scoped terminal action",
            )
        return action

    async def list_recoverable_actions(
        self,
        *,
        now: datetime,
    ) -> Sequence[DurableActionRecord]:
        def is_recoverable(action: DurableActionRecord) -> bool:
            if action.state == DurableActionState.OPEN:
                return action.claim_deadline <= now
            if action.state in (DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED):
                return action.lease_deadline is not None and action.lease_deadline <= now
            return False

        return sorted(
            (action for action in self.actions.values() if is_recoverable(action)),
            key=lambda action: action.action_id,
        )

    async def get_settlement(self, session_id: SessionId) -> SessionSettlementRecord | None:
        return self.settlements.get(session_id)

    async def open_action(self, action: NewDurableAction) -> DurableActionRecord | None:
        if action.action_id in self.actions or await self.get_active_action(action.session_id):
            return None
        opened = DurableActionRecord.model_validate(
            action.model_dump()
            | {
                "state": DurableActionState.OPEN,
                "claim_deadline": self.db_now + DURABLE_ACTION_CLAIM_WINDOW,
                "claim_owner_id": None,
                "fence": None,
                "lease_deadline": None,
                "stop_requested_at": None,
                "terminal_result": None,
                "write_epoch_id": None,
            }
        )
        self.actions[action.action_id] = opened
        return opened

    async def claim_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
    ) -> DurableActionRecord | None:
        action = self.actions.get(action_id)
        if action is None or action.state != DurableActionState.OPEN or action.claim_deadline <= self.db_now:
            return None
        claimed = action.model_copy(
            update={
                "state": DurableActionState.CLAIMED,
                "claim_owner_id": owner_id,
                "fence": make_action_fence(1),
                "lease_deadline": self.db_now + DURABLE_ACTION_LEASE_WINDOW,
            }
        )
        self.actions[action_id] = claimed
        return claimed

    async def renew_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
        fence: ActionFence,
    ) -> bool:
        action = self.actions.get(action_id)
        if (
            action is None
            or action.claim_owner_id != owner_id
            or action.fence != fence
            or action.lease_deadline is None
            or action.lease_deadline <= self.db_now
        ):
            return False
        self.actions[action_id] = action.model_copy(
            update={"lease_deadline": self.db_now + DURABLE_ACTION_LEASE_WINDOW}
        )
        return True

    async def request_stop(
        self,
        *,
        action_id: ActionId,
        session_id: SessionId,
        user_id: UserId,
        assistant_message_id: MessageId,
    ) -> DurableActionRecord | None:
        action = self.actions.get(action_id)
        if (
            action is None
            or action.session_id != session_id
            or action.user_id != user_id
            or action.assistant_message_id != assistant_message_id
            or action.state not in (DurableActionState.CLAIMED, DurableActionState.STOP_REQUESTED)
            or action.lease_deadline is None
            or action.lease_deadline <= self.db_now
        ):
            return None
        stopped = action.model_copy(
            update={
                "state": DurableActionState.STOP_REQUESTED,
                "stop_requested_at": action.stop_requested_at or self.db_now,
            }
        )
        self.actions[action_id] = stopped
        return stopped

    async def terminalize_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
        fence: ActionFence,
        opened_revision: SessionRevision,
        settlement: TerminalSettlement,
    ) -> bool:
        return self._finish(
            action_id,
            DurableActionState.CLOSED,
            settlement,
            claim_owner_id=owner_id,
            fence=fence,
            opened_revision=opened_revision,
            db_now=self.db_now,
        )

    async def expire_action(
        self,
        *,
        action_id: ActionId,
        settlement: TerminalSettlement,
    ) -> bool:
        return self._finish(action_id, DurableActionState.EXPIRED, settlement, db_now=self.db_now)

    def _finish(
        self,
        action_id: ActionId,
        state: DurableActionState,
        settlement: TerminalSettlement,
        **expected: object,
    ) -> bool:
        if settlement.action_id != action_id:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                "Durable terminal settlement action ID does not match the command action ID",
            )
        action = self.actions.get(action_id)
        if action is None:
            return False
        for field, value in expected.items():
            if field != "db_now" and getattr(action, field) != value:
                return False
        self.actions[action_id] = action.model_copy(update={"state": state, "terminal_result": settlement.result})
        current = self.settlements.get(action.session_id)
        if current is not None and current.status == RuntimeHistoryStatus.UNSETTLED:
            self.settlements[action.session_id] = current.model_copy(
                update={
                    "status": RuntimeHistoryStatus.SETTLED,
                    "settled_revision": settlement.revision,
                    "settlement_generation": settlement.generation,
                    "selection_kind": settlement.selection_kind,
                    "selected_message_id": settlement.selected_message_id,
                    "settled_action_id": settlement.action_id,
                    "updated_at": self.db_now,
                }
            )
        return True

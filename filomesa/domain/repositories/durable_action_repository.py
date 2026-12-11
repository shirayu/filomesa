"""Repository contract for durable action lifecycle and settlement."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.durable_action_state import (
    DurableActionCorrelation,
    DurableActionRecord,
    NewDurableAction,
    SessionSettlementRecord,
    TerminalSettlement,
)
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
    MessageId,
    SessionId,
    SessionRevision,
    UserId,
)


@runtime_checkable
class DurableActionQueryRepositoryInterface(Protocol):
    async def get_db_now(self) -> datetime: ...  # pragma: no cover

    async def get_action(
        self,
        identity: ActionId | DurableActionCorrelation,
    ) -> DurableActionRecord | None: ...  # pragma: no cover

    async def get_active_action(self, session_id: SessionId) -> DurableActionRecord | None: ...  # pragma: no cover

    async def get_owner_scoped_terminal_action(
        self,
        *,
        session_id: SessionId,
        action_id: ActionId,
    ) -> DurableActionRecord: ...  # pragma: no cover

    async def get_settlement(self, session_id: SessionId) -> SessionSettlementRecord | None: ...  # pragma: no cover


@runtime_checkable
class DurableActionStopRepositoryInterface(Protocol):
    async def request_stop(
        self,
        *,
        action_id: ActionId,
        session_id: SessionId,
        user_id: UserId,
        assistant_message_id: MessageId,
    ) -> DurableActionRecord | None: ...  # pragma: no cover


@runtime_checkable
class DurableActionRepositoryInterface(
    DurableActionQueryRepositoryInterface, DurableActionStopRepositoryInterface, Protocol
):
    async def open_action(self, action: NewDurableAction) -> DurableActionRecord | None: ...  # pragma: no cover

    async def claim_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
    ) -> DurableActionRecord | None: ...  # pragma: no cover

    async def renew_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
        fence: ActionFence,
    ) -> bool: ...  # pragma: no cover

    async def request_stop(
        self,
        *,
        action_id: ActionId,
        session_id: SessionId,
        user_id: UserId,
        assistant_message_id: MessageId,
    ) -> DurableActionRecord | None: ...  # pragma: no cover

    async def terminalize_action(
        self,
        *,
        action_id: ActionId,
        owner_id: ActionOwnerId,
        fence: ActionFence,
        opened_revision: SessionRevision,
        settlement: TerminalSettlement,
    ) -> bool: ...  # pragma: no cover

    async def expire_action(
        self,
        *,
        action_id: ActionId,
        settlement: TerminalSettlement,
    ) -> bool: ...  # pragma: no cover

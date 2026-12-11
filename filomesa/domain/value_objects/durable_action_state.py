"""Persisted durable action and settlement state."""

from datetime import datetime, timedelta

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.durable_action_contract import DurableActionTarget
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    ActionFence,
    ActionId,
    ActionOwnerId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    SettlementGeneration,
    UserId,
    WriteEpochId,
)
from filomesa.domain.value_objects.json_types import JsonObject

DURABLE_ACTION_CLAIM_WINDOW = timedelta(seconds=10)
DURABLE_ACTION_LEASE_WINDOW = timedelta(seconds=30)


class DurableActionBinding(BaseModel):
    """Immutable identity and recovery binding for a durable action."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action_id: ActionId
    request_correlation_id: RequestCorrelationId
    session_id: SessionId
    user_id: UserId
    kind: DurableActionKind
    effect: SettlementEffect
    target: DurableActionTarget
    target_digest: str
    assistant_message_id: MessageId
    base_revision: SessionRevision
    opened_revision: SessionRevision
    fallback_selection_kind: RuntimeSelectionKind
    fallback_message_id: MessageId | None


class NewDurableAction(DurableActionBinding):
    """Open-command input; the database creates its lifecycle values."""


class DurableActionRecord(DurableActionBinding):
    """Persisted durable action including database-owned lifecycle values."""

    state: DurableActionState
    claim_deadline: datetime
    claim_owner_id: ActionOwnerId | None
    fence: ActionFence | None
    lease_deadline: datetime | None
    stop_requested_at: datetime | None
    terminal_result: JsonObject | None
    write_epoch_id: WriteEpochId | None


class DurableActionCorrelation(BaseModel):
    """Owner-scoped retry identity, independent of a generated action ID."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    user_id: UserId
    request_correlation_id: RequestCorrelationId


class SessionSettlementRecord(BaseModel):
    """Canonical settlement header read under the action transaction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    session_id: SessionId
    status: RuntimeHistoryStatus
    settled_revision: SessionRevision | None
    settlement_generation: SettlementGeneration
    selection_kind: RuntimeSelectionKind | None
    selected_message_id: MessageId | None
    settled_action_id: ActionId | None
    updated_at: datetime


class TerminalSettlement(BaseModel):
    """Atomic terminal result written with action closure."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    action_id: ActionId
    revision: SessionRevision
    generation: SettlementGeneration
    selection_kind: RuntimeSelectionKind
    selected_message_id: MessageId | None
    result: JsonObject


class DurableFallbackSelection(BaseModel):
    """Stored recovery selection bound at action admission."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: RuntimeSelectionKind
    message_id: MessageId | None

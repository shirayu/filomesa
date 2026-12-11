"""Payload ownership contracts for durable runtime history reconciliation."""

from datetime import datetime
from typing import Annotated, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, TypeAdapter, model_validator

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    EmptyRuntimeSelectionKind,
    RuntimeHistorySettledStatus,
    RuntimeHistoryStatus,
    RuntimeHistoryUnsettledStatus,
    RuntimeSelectionKind,
    SelectedLeafRuntimeSelectionKind,
)
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    DurationMilliseconds,
    MessageId,
    SessionId,
    SessionRevision,
    SettlementGeneration,
)
from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.workflow_execution_history_models import (
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)


class _ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Selection(_ContractModel):
    expected_kind: ClassVar[RuntimeSelectionKind]

    @model_validator(mode="after")
    def validate_kind(self) -> Self:
        if _field_value(self, "kind") != self.expected_kind.value:
            raise ValueError(f"kind must be {self.expected_kind.value}")
        return self


class EmptySelection(_Selection):
    expected_kind = RuntimeSelectionKind.EMPTY
    kind: EmptyRuntimeSelectionKind


class SelectedLeaf(_Selection):
    expected_kind = RuntimeSelectionKind.SELECTED_LEAF
    kind: SelectedLeafRuntimeSelectionKind
    message_id: MessageId


_DISCRIMINATOR_PAYLOAD: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


def _field_value(value: object, field_name: str) -> str:
    if isinstance(value, dict):
        return str(_DISCRIMINATOR_PAYLOAD.validate_python(value).get(field_name, ""))
    return str(getattr(value, field_name, ""))


def _selection_kind(value: object) -> str:
    return _field_value(value, "kind")


RuntimeSelection = Annotated[
    Annotated[EmptySelection, Tag(RuntimeSelectionKind.EMPTY)]
    | Annotated[SelectedLeaf, Tag(RuntimeSelectionKind.SELECTED_LEAF)],
    Discriminator(_selection_kind),
]


class RuntimeHistoryUnsettled(_ContractModel):
    status: RuntimeHistoryUnsettledStatus
    session_id: SessionId
    retry_deadline_utc: datetime
    minimum_retry_after_ms: DurationMilliseconds = Field(ge=0)


class RuntimeWorkflowHistory(_ContractModel):
    execution: WorkflowExecutionRecord
    steps: tuple[WorkflowExecutionStepRecord, ...]


class RuntimeHistoryActionSettlement(_ContractModel):
    action_id: ActionId
    action_kind: DurableActionKind
    revision: SessionRevision
    settlement_generation: SettlementGeneration
    selected_message_id: MessageId
    terminal_result: JsonObject


class RuntimeHistorySettled(_ContractModel):
    status: RuntimeHistorySettledStatus
    session_id: SessionId
    revision: SessionRevision
    settlement_generation: SettlementGeneration
    selection: RuntimeSelection
    messages: tuple[ChatMessage, ...]
    workflow_history: tuple[RuntimeWorkflowHistory, ...]
    action_settlement: RuntimeHistoryActionSettlement | None = None


def _history_status(value: object) -> str:
    return _field_value(value, "status")


RuntimeHistoryResult = Annotated[
    Annotated[RuntimeHistoryUnsettled, Tag(RuntimeHistoryStatus.UNSETTLED)]
    | Annotated[RuntimeHistorySettled, Tag(RuntimeHistoryStatus.SETTLED)],
    Discriminator(_history_status),
]


class RuntimeHistoryProbeSettled(_ContractModel):
    status: RuntimeHistorySettledStatus
    revision: SessionRevision
    settlement_generation: SettlementGeneration


class RuntimeHistoryProbeUnsettled(_ContractModel):
    status: RuntimeHistoryUnsettledStatus
    retry_deadline_utc: datetime
    minimum_retry_after_ms: DurationMilliseconds = Field(ge=0)


RuntimeHistoryProbeResult = Annotated[
    Annotated[RuntimeHistoryProbeSettled, Tag(RuntimeHistoryStatus.SETTLED)]
    | Annotated[RuntimeHistoryProbeUnsettled, Tag(RuntimeHistoryStatus.UNSETTLED)],
    Discriminator(_history_status),
]

"""Boundary models for durable action admission and public control."""

from datetime import datetime
from typing import Annotated, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, TypeAdapter, model_validator

from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeSelectionKind,
    SettlementEffect,
    StopResultStatus,
)
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    DurationMilliseconds,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    SettlementGeneration,
)
from filomesa.domain.value_objects.json_types import JsonObject


class _ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _ActionTarget(_ContractModel):
    expected_kind: ClassVar[DurableActionKind]
    action_kind: DurableActionKind

    @model_validator(mode="after")
    def validate_action_kind(self) -> Self:
        if self.action_kind != self.expected_kind:
            raise ValueError(f"action_kind must be {self.expected_kind.value}")
        return self


class SendActionTarget(_ActionTarget):
    expected_kind = DurableActionKind.SEND
    user_message_id: MessageId
    parent_message_id: MessageId | None
    assistant_message_id: MessageId


class EditSubmitActionTarget(_ActionTarget):
    expected_kind = DurableActionKind.EDIT_SUBMIT
    source_user_message_id: MessageId
    edited_user_message_id: MessageId
    parent_message_id: MessageId | None
    assistant_message_id: MessageId


class ResendActionTarget(_ActionTarget):
    expected_kind = DurableActionKind.RESEND
    source_user_message_id: MessageId
    resent_user_message_id: MessageId
    parent_message_id: MessageId | None
    assistant_message_id: MessageId


class RegenerateActionTarget(_ActionTarget):
    expected_kind = DurableActionKind.REGENERATE
    source_assistant_message_id: MessageId
    parent_user_message_id: MessageId
    assistant_message_id: MessageId


class ContinueActionTarget(_ActionTarget):
    expected_kind = DurableActionKind.CONTINUE
    source_assistant_message_id: MessageId
    parent_message_id: MessageId | None
    assistant_message_id: MessageId
    delete_source: bool
    edited_content_digest: str | None = Field(default=None, min_length=64, max_length=64)


_DISCRIMINATOR_PAYLOAD: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


def _action_kind(value: object) -> str:
    if isinstance(value, dict):
        return str(_DISCRIMINATOR_PAYLOAD.validate_python(value).get("action_kind", ""))
    return str(getattr(value, "action_kind", ""))


DurableActionTarget = Annotated[
    Annotated[SendActionTarget, Tag(DurableActionKind.SEND)]
    | Annotated[EditSubmitActionTarget, Tag(DurableActionKind.EDIT_SUBMIT)]
    | Annotated[ResendActionTarget, Tag(DurableActionKind.RESEND)]
    | Annotated[RegenerateActionTarget, Tag(DurableActionKind.REGENERATE)]
    | Annotated[ContinueActionTarget, Tag(DurableActionKind.CONTINUE)],
    Discriminator(_action_kind),
]


class OpenDurableAction(_ContractModel):
    session_id: SessionId
    request_correlation_id: RequestCorrelationId
    expected_revision: SessionRevision
    target: DurableActionTarget


class DurableControlFrame(_ContractModel):
    action_id: ActionId
    request_correlation_id: RequestCorrelationId
    assistant_message_id: MessageId
    action_kind: DurableActionKind


class StopActionRequest(_ContractModel):
    action_id: ActionId


class _StopResult(_ContractModel):
    expected_status: ClassVar[StopResultStatus]
    status: StopResultStatus

    @model_validator(mode="after")
    def validate_status(self) -> Self:
        if self.status != self.expected_status:
            raise ValueError(f"status must be {self.expected_status.value}")
        return self


class StopPending(_StopResult):
    expected_status = StopResultStatus.PENDING
    status: StopResultStatus = StopResultStatus.PENDING
    action_id: ActionId
    retry_deadline_utc: datetime
    minimum_retry_after_ms: DurationMilliseconds = Field(ge=0)


class TerminalSessionDeleted(_StopResult):
    expected_status = StopResultStatus.SESSION_DELETED
    status: StopResultStatus = StopResultStatus.SESSION_DELETED
    session_id: SessionId


class TerminalActionSettlement(_StopResult):
    expected_status = StopResultStatus.COMPLETE
    status: StopResultStatus = StopResultStatus.COMPLETE
    action_id: ActionId
    action_kind: DurableActionKind
    session_id: SessionId
    revision: SessionRevision
    settlement_generation: SettlementGeneration
    selection_kind: RuntimeSelectionKind
    selected_message_id: MessageId | None
    terminal_result: JsonObject


def _stop_status(value: object) -> str:
    if isinstance(value, dict):
        return str(_DISCRIMINATOR_PAYLOAD.validate_python(value).get("status", ""))
    return str(getattr(value, "status", ""))


StopActionResult = Annotated[
    Annotated[TerminalActionSettlement, Tag(StopResultStatus.COMPLETE)]
    | Annotated[StopPending, Tag(StopResultStatus.PENDING)]
    | Annotated[TerminalSessionDeleted, Tag(StopResultStatus.SESSION_DELETED)],
    Discriminator(_stop_status),
]


ACTION_EFFECT_BY_KIND: dict[DurableActionKind, SettlementEffect] = {
    DurableActionKind.SEND: SettlementEffect.HISTORY_BLOCKING,
    DurableActionKind.EDIT_SUBMIT: SettlementEffect.HISTORY_BLOCKING,
    DurableActionKind.RESEND: SettlementEffect.HISTORY_BLOCKING,
    DurableActionKind.REGENERATE: SettlementEffect.TREE_STABLE,
    DurableActionKind.CONTINUE: SettlementEffect.TREE_STABLE,
}

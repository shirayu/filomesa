"""Closed frontend adapter and terminal handoff transport models."""

from typing import Annotated, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Discriminator, Field, Tag, TypeAdapter, model_validator

from filomesa.domain.value_objects.durable_runtime_contract import (
    ReconciliationResultKind,
    RuntimeContractVersion,
    TerminalHandoffReason,
)
from filomesa.domain.value_objects.identifiers import DurationMilliseconds, SessionId
from filomesa.domain.value_objects.runtime_history_contract import RuntimeHistorySettled


class _ContractModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _Result(_ContractModel):
    expected_kind: ClassVar[ReconciliationResultKind]
    kind: ReconciliationResultKind

    @model_validator(mode="after")
    def validate_kind(self) -> Self:
        if self.kind != self.expected_kind:
            raise ValueError(f"kind must be {self.expected_kind.value}")
        return self


class ReconciliationSettled(_Result):
    expected_kind = ReconciliationResultKind.SETTLED
    payload: RuntimeHistorySettled


class ReconciliationUnsettled(_Result):
    expected_kind = ReconciliationResultKind.UNSETTLED
    minimum_retry_after_ms: DurationMilliseconds = Field(ge=0)


class ReconciliationTransientFailure(_Result):
    expected_kind = ReconciliationResultKind.TRANSIENT_FAILURE
    cause: str = Field(min_length=1)


class _Handoff(_ContractModel):
    expected_kind: ClassVar[TerminalHandoffReason]
    kind: TerminalHandoffReason

    @model_validator(mode="after")
    def validate_kind(self) -> Self:
        if self.kind != self.expected_kind:
            raise ValueError(f"kind must be {self.expected_kind.value}")
        return self


class AuthRequiredHandoff(_Handoff):
    expected_kind = TerminalHandoffReason.AUTH_REQUIRED


class SessionGoneHandoff(_Handoff):
    expected_kind = TerminalHandoffReason.SESSION_GONE
    session_id: SessionId


class UpgradeRequiredHandoff(_Handoff):
    expected_kind = TerminalHandoffReason.UPGRADE_REQUIRED
    expected_version: RuntimeContractVersion


class ContractFailureHandoff(_Handoff):
    expected_kind = TerminalHandoffReason.CONTRACT_FAILURE
    cause: str = Field(min_length=1)


class TransientExhaustedHandoff(_Handoff):
    expected_kind = TerminalHandoffReason.TRANSIENT_EXHAUSTED
    attempts: int = Field(ge=5, le=5)


_DISCRIMINATOR_PAYLOAD: TypeAdapter[dict[str, object]] = TypeAdapter(dict[str, object])


def _kind(value: object) -> str:
    if isinstance(value, dict):
        return str(_DISCRIMINATOR_PAYLOAD.validate_python(value).get("kind", ""))
    return str(getattr(value, "kind", ""))


TerminalHandoff = Annotated[
    Annotated[AuthRequiredHandoff, Tag(TerminalHandoffReason.AUTH_REQUIRED)]
    | Annotated[SessionGoneHandoff, Tag(TerminalHandoffReason.SESSION_GONE)]
    | Annotated[UpgradeRequiredHandoff, Tag(TerminalHandoffReason.UPGRADE_REQUIRED)]
    | Annotated[ContractFailureHandoff, Tag(TerminalHandoffReason.CONTRACT_FAILURE)]
    | Annotated[TransientExhaustedHandoff, Tag(TerminalHandoffReason.TRANSIENT_EXHAUSTED)],
    Discriminator(_kind),
]


class ReconciliationTerminalHandoff(_Result):
    expected_kind = ReconciliationResultKind.TERMINAL_HANDOFF
    handoff: TerminalHandoff


ReconciliationAdapterResult = Annotated[
    Annotated[ReconciliationSettled, Tag(ReconciliationResultKind.SETTLED)]
    | Annotated[ReconciliationUnsettled, Tag(ReconciliationResultKind.UNSETTLED)]
    | Annotated[ReconciliationTransientFailure, Tag(ReconciliationResultKind.TRANSIENT_FAILURE)]
    | Annotated[ReconciliationTerminalHandoff, Tag(ReconciliationResultKind.TERMINAL_HANDOFF)],
    Discriminator(_kind),
]

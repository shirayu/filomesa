"""Runtime evidence for policy-approved persisted chat mutations."""

from collections.abc import Mapping, Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationOperationScope,
    PersistedMutationPolicy,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedMutationStreamKind,
    get_persisted_mutation_policy,
)


class PersistedMutationExecutionContext(BaseModel):
    """Explicit policy vocabulary required by every persisted mutation executor."""

    model_config = ConfigDict(frozen=True)

    mutation_id: PersistedMutationId
    caller_kind: PersistedMutationCallerKind
    persisted_step_kind: PersistedMutationStepKind
    evidence_source: PersistedMutationRevisionBatonSource
    stream_kind: PersistedMutationStreamKind | None = None


class PersistedMutationCallerOutcomeStatus(StrEnum):
    """Closed result vocabulary for caller-policy adapters."""

    PROCESSED = "processed"
    PROCESSED_WITH_ERROR = "processed_with_error"
    ERROR = "error"


class PersistedMutationCallerOutcome(BaseModel):
    """Internal maintenance outcome kept separate from mutation evidence."""

    model_config = ConfigDict(frozen=True)

    mutation_id: PersistedMutationId
    caller_kind: PersistedMutationCallerKind
    persisted_step_kind: PersistedMutationStepKind
    evidence_source: PersistedMutationRevisionBatonSource
    session_id: SessionId
    session_revision: SessionRevision
    status: PersistedMutationCallerOutcomeStatus


class PersistedMutationExecutionEvidence(BaseModel):
    """Backend-owned evidence that a persisted mutation policy was applied."""

    model_config = ConfigDict(frozen=True)

    mutation_id: PersistedMutationId
    persisted_step_kind: PersistedMutationStepKind
    conflict_policy: PersistedMutationConflictPolicy
    source: PersistedMutationRevisionBatonSource
    caller_kind: PersistedMutationCallerKind
    session_id: SessionId
    session_revision: SessionRevision
    message_id: MessageId | None = None
    deleted_source_message_id: MessageId | None = None
    stream_kind: PersistedMutationStreamKind | None = None
    replayed: bool


class PersistedMutationResult[TMutationValue]:
    """Internal command result paired with backend-owned success evidence."""

    def __init__(self, *, value: TMutationValue, evidence: PersistedMutationExecutionEvidence) -> None:
        self.value = value
        self.evidence = evidence


class PersistedMessageMutationResult(BaseModel):
    """Message mutation result produced by the retry/no-op executor."""

    model_config = ConfigDict(frozen=True)

    message: ChatMessage
    session_revision: SessionRevision
    evidence: PersistedMutationExecutionEvidence


class PersistedSessionMutationResult(BaseModel):
    """Session mutation result produced by create/save executors."""

    model_config = ConfigDict(frozen=True)

    session: ChatSession
    evidence: PersistedMutationExecutionEvidence


class PersistedSaveMutationResult(BaseModel):
    """Existing-session save result with its canonical revision baton."""

    model_config = ConfigDict(frozen=True)

    session: ChatSession
    persisted_messages: list[ChatMessage]
    evidence: PersistedMutationExecutionEvidence


type PersistedMutationEvidenceInput = Sequence[PersistedMutationExecutionEvidence]


class PersistedAssistantMessageResult:
    """Assistant message persistence result with named result attributes."""

    def __init__(
        self,
        *,
        message: ChatMessage,
        session_revision: SessionRevision,
        evidence: PersistedMutationExecutionEvidence,
    ) -> None:
        self.message = message
        self.session_revision = session_revision
        self.evidence = evidence


class PersistedContinuationMessageResult:
    """Continuation persistence result with named result attributes."""

    def __init__(
        self,
        *,
        message: ChatMessage,
        deleted_source_message_id: MessageId | None,
        session_revision: SessionRevision,
        evidence: PersistedMutationExecutionEvidence,
    ) -> None:
        self.message = message
        self.deleted_source_message_id = deleted_source_message_id
        self.session_revision = session_revision
        self.evidence = evidence


def build_persisted_mutation_evidence_by_step(
    evidence_items: PersistedMutationEvidenceInput | None,
) -> dict[PersistedMutationStepKind, PersistedMutationExecutionEvidence]:
    """Return evidence keyed only by each evidence object's own persisted step."""
    if evidence_items is None:
        return {}
    if isinstance(evidence_items, Mapping):
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "Persisted mutation evidence input must be a typed sequence, not a mapping.",
        )
    resolved: dict[PersistedMutationStepKind, PersistedMutationExecutionEvidence] = {}
    for evidence in evidence_items:
        step = evidence.persisted_step_kind
        existing = resolved.get(step)
        if existing is not None and existing != evidence:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                f"Duplicate persisted mutation evidence for {step.value}.",
            )
        resolved[step] = evidence
    return resolved


def persisted_step_kind_for_runtime(
    policy: PersistedMutationPolicy,
    stream_kind: PersistedMutationStreamKind | None,
) -> PersistedMutationStepKind:
    """Return the externally reported persisted step kind for runtime-specific policies."""
    if policy.mutation_id == PersistedMutationId.ABORT_PARTIAL:
        if stream_kind == PersistedMutationStreamKind.SEND:
            return PersistedMutationStepKind.ABORT_SEND_PARTIAL_PERSIST
        if stream_kind == PersistedMutationStreamKind.CONTINUATION:
            return PersistedMutationStepKind.ABORT_CONTINUATION_PARTIAL_PERSIST
    return policy.persisted_step_kind


def require_execution_context(
    execution: PersistedMutationExecutionContext,
    *,
    conflict_policy: PersistedMutationConflictPolicy,
    operation_scope: PersistedMutationOperationScope,
) -> PersistedMutationPolicy:
    policy = get_persisted_mutation_policy(execution.mutation_id)
    if policy.conflict_policy != conflict_policy or policy.operation_scope != operation_scope:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{execution.mutation_id.value} is not allowed for this persisted mutation executor",
        )
    if execution.caller_kind not in policy.caller_kinds:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{execution.mutation_id.value} is not allowed for {execution.caller_kind.value}",
        )
    if policy.stream_kinds:
        if execution.stream_kind not in policy.stream_kinds:
            raise AppException(
                ServerErrorCode.INTERNAL_ERROR,
                f"{execution.mutation_id.value} requires an allowed runtime stream kind",
            )
    elif execution.stream_kind is not None:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{execution.mutation_id.value} does not accept a runtime stream kind",
        )
    expected_step_kind = persisted_step_kind_for_runtime(policy, execution.stream_kind)
    if execution.persisted_step_kind != expected_step_kind:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{execution.mutation_id.value} requires persisted step {expected_step_kind.value}",
        )
    if execution.evidence_source != policy.revision_baton_source:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"{execution.mutation_id.value} requires evidence source {policy.revision_baton_source.value}",
        )
    return policy


def build_execution_evidence(
    execution: PersistedMutationExecutionContext,
    policy: PersistedMutationPolicy,
    *,
    session_id: SessionId,
    session_revision: SessionRevision,
    replayed: bool,
    message_id: MessageId | None = None,
    deleted_source_message_id: MessageId | None = None,
) -> PersistedMutationExecutionEvidence:
    return PersistedMutationExecutionEvidence(
        mutation_id=execution.mutation_id,
        persisted_step_kind=execution.persisted_step_kind,
        conflict_policy=policy.conflict_policy,
        source=execution.evidence_source,
        caller_kind=execution.caller_kind,
        session_id=session_id,
        session_revision=session_revision,
        message_id=message_id,
        deleted_source_message_id=deleted_source_message_id,
        stream_kind=execution.stream_kind,
        replayed=replayed,
    )

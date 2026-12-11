"""Test builders for use-case results that require persisted mutation evidence."""

from filomesa.domain.value_objects.identifiers import SessionId, SessionRevision
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMutationExecutionEvidence,
    persisted_step_kind_for_runtime,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationId,
    PersistedMutationStreamKind,
    get_persisted_mutation_policy,
)


def make_persisted_mutation_evidence(
    *,
    session_id: SessionId,
    session_revision: SessionRevision,
    mutation_id: PersistedMutationId,
    caller_kind: PersistedMutationCallerKind,
    stream_kind: PersistedMutationStreamKind | None = None,
) -> PersistedMutationExecutionEvidence:
    """Build structurally valid evidence for presentation-only mock results."""
    policy = get_persisted_mutation_policy(mutation_id)
    return PersistedMutationExecutionEvidence(
        mutation_id=mutation_id,
        persisted_step_kind=persisted_step_kind_for_runtime(policy, stream_kind),
        conflict_policy=policy.conflict_policy,
        source=policy.revision_baton_source,
        caller_kind=caller_kind,
        session_id=session_id,
        session_revision=session_revision,
        stream_kind=stream_kind,
        replayed=False,
    )

import {
  PERSISTED_MUTATION_STEP_KIND,
  type PersistedMutationEvidenceByStep,
  type PersistedMutationExecutionEvidence,
  type PersistedMutationStepKind,
} from "@/types/api/contracts.gen";
import type { MessageId, SessionId, SessionRevision } from "@/types/semantic-types.gen";

export type PersistedActionStep = PersistedMutationStepKind;
export type PersistedActionFailureStep = PersistedActionStep | "automation-before-stream" | "stream-finished-workflow";

export type ExistingSessionPersistenceEvidenceKind =
  | "mutation-response"
  | "stream-metadata"
  | "stop-settlement"
  | "runtime-history-settlement"
  | "canonical-revision-baton";

export interface ExistingSessionPersistenceEvidence {
  kind: ExistingSessionPersistenceEvidenceKind;
  sessionId: SessionId;
  revision: SessionRevision;
  step: PersistedActionStep;
  messageId?: MessageId | null;
  deletedSourceMessageId?: MessageId | null;
}

export interface PersistenceNotRequiredEvidence {
  kind: "not-required";
  step: PersistedActionFailureStep;
}

export type PersistenceEvidence = ExistingSessionPersistenceEvidence | PersistenceNotRequiredEvidence;

export const createMutationResponsePersistenceEvidence = ({
  sessionId,
  revision,
  step,
  messageId,
  deletedSourceMessageId,
}: {
  sessionId: SessionId;
  revision: SessionRevision;
  step: PersistedActionStep;
  messageId?: MessageId | null;
  deletedSourceMessageId?: MessageId | null;
}): ExistingSessionPersistenceEvidence => ({
  kind: "mutation-response",
  sessionId,
  revision,
  step,
  messageId,
  deletedSourceMessageId,
});

export const createStreamMetadataPersistenceEvidence = ({
  sessionId,
  revision,
  step,
  messageId,
  deletedSourceMessageId,
}: {
  sessionId: SessionId;
  revision: SessionRevision;
  step: PersistedActionStep;
  messageId?: MessageId | null;
  deletedSourceMessageId?: MessageId | null;
}): ExistingSessionPersistenceEvidence => ({
  kind: "stream-metadata",
  sessionId,
  revision,
  step,
  messageId,
  deletedSourceMessageId,
});

export const createStreamMetadataPersistenceEvidenceFromMutationEvidence = (
  evidence: PersistedMutationExecutionEvidence,
): ExistingSessionPersistenceEvidence => ({
  kind: "stream-metadata",
  sessionId: evidence.session_id,
  revision: evidence.session_revision,
  step: evidence.persisted_step_kind,
  messageId: evidence.message_id,
  deletedSourceMessageId: evidence.deleted_source_message_id,
});

export const getStreamPersistenceEvidenceForStep = (
  evidenceByStep: PersistedMutationEvidenceByStep | null | undefined,
  fallbackEvidence: PersistedMutationExecutionEvidence | null | undefined,
  stepKind: PersistedMutationStepKind,
): PersistedMutationExecutionEvidence | undefined =>
  evidenceByStep?.[stepKind] ?? (fallbackEvidence?.persisted_step_kind === stepKind ? fallbackEvidence : undefined);

export const assistantStreamPersistedMutationStepKind = ({
  isContinuation,
}: {
  isContinuation: boolean;
}): PersistedMutationStepKind =>
  isContinuation
    ? PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST
    : PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST;

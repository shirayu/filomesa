/**
 * Fixture builders for backend persisted-mutation stream evidence.
 *
 * These build backend-shaped `evidence_by_step` payloads used as test inputs
 * for the production persisted-action pipeline. They are input fixtures only:
 * assertions must still run the production outcome builder and save-status
 * classifier, never re-derive expectations from these helpers.
 */
import {
  PERSISTED_MUTATION_CALLER_KIND,
  PERSISTED_MUTATION_CONFLICT_POLICY,
  PERSISTED_MUTATION_ID,
  PERSISTED_MUTATION_REVISION_BATON_SOURCE,
  PERSISTED_MUTATION_STEP_KIND,
  PERSISTED_MUTATION_STREAM_KIND,
  type PersistedMutationEvidenceByStep,
  type PersistedMutationExecutionEvidence,
  type PersistedMutationId,
  type PersistedMutationStepKind,
} from "@/types/api/contracts.gen";
import type { MessageId, SessionId, SessionRevision } from "@/types/semantic-types.gen";

const DEFAULT_MUTATION_ID_BY_STEP: Partial<Record<PersistedMutationStepKind, PersistedMutationId>> = {
  [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: PERSISTED_MUTATION_ID.SEND_USER_MESSAGE,
  [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: PERSISTED_MUTATION_ID.SEND_ASSISTANT_MESSAGE,
  [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST]: PERSISTED_MUTATION_ID.CONTINUE_ASSISTANT_MESSAGE,
  [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: PERSISTED_MUTATION_ID.SAVE_MESSAGES,
};

export const buildStreamPersistedStepEvidence = ({
  step,
  sessionId,
  sessionRevision,
  messageId,
  overrides,
}: {
  step: PersistedMutationStepKind;
  sessionId: SessionId;
  sessionRevision: SessionRevision;
  messageId: MessageId | null;
  overrides?: Partial<PersistedMutationExecutionEvidence>;
}): PersistedMutationExecutionEvidence => ({
  // lint: primitive-type-exempt - generated persisted mutation policy field, not a domain identifier
  mutation_id: DEFAULT_MUTATION_ID_BY_STEP[step] ?? PERSISTED_MUTATION_ID.SEND_ASSISTANT_MESSAGE,
  persisted_step_kind: step,
  conflict_policy: PERSISTED_MUTATION_CONFLICT_POLICY.RETRY_NOOP,
  source: PERSISTED_MUTATION_REVISION_BATON_SOURCE.STREAM_METADATA,
  caller_kind: PERSISTED_MUTATION_CALLER_KIND.CHAT_STREAM_SEND_API,
  session_id: sessionId,
  session_revision: sessionRevision,
  message_id: messageId,
  stream_kind: PERSISTED_MUTATION_STREAM_KIND.SEND,
  replayed: false,
  ...overrides,
});

export const buildStreamEvidenceByStep = (
  entries: readonly {
    step: PersistedMutationStepKind;
    sessionId: SessionId;
    sessionRevision: SessionRevision;
    messageId: MessageId | null;
    overrides?: Partial<PersistedMutationExecutionEvidence>;
  }[],
): PersistedMutationEvidenceByStep =>
  Object.fromEntries(entries.map((entry) => [entry.step, buildStreamPersistedStepEvidence(entry)]));

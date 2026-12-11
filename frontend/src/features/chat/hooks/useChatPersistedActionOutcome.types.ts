import type {
  ExistingSessionPersistenceEvidence,
  PersistedActionFailureStep,
  PersistedActionStep,
  PersistenceEvidence,
} from "@/features/chat/persistence/evidence";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { MessageId } from "@/types/semantic-types.gen";

export type {
  ExistingSessionPersistenceEvidence,
  PersistedActionFailureStep,
  PersistedActionStep,
  PersistenceEvidence,
};

export type EvidenceByPersistedActionStep = Partial<Record<PersistedActionStep, ExistingSessionPersistenceEvidence>>;
export type MessageIdByPersistedActionStep = Partial<Record<PersistedActionStep, MessageId>>;

export const PERSISTED_ACTION_KIND = {
  CONTINUE_ASSISTANT: "continue-assistant",
  EDIT_SAVE: "edit-save",
  EDIT_SAVE_AND_SUBMIT: "edit-save-and-submit",
  REGENERATE_ASSISTANT: "regenerate-assistant",
  RESEND_USER_MESSAGE: "resend-user-message",
  SEND_MESSAGE: "send-message",
  STOP_PARTIAL_ASSISTANT: "stop-partial-assistant",
  STOP_PARTIAL_CONTINUATION: "stop-partial-continuation",
  SAVE_ONLY_MESSAGE: "save-only-message",
} as const;

export type PersistedActionKind = (typeof PERSISTED_ACTION_KIND)[keyof typeof PERSISTED_ACTION_KIND];

export const PERSISTED_ACTION_REQUIRED_STEPS: Readonly<Record<PersistedActionKind, readonly PersistedActionStep[]>> = {
  [PERSISTED_ACTION_KIND.SEND_MESSAGE]: [
    PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
    PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
  ],
  [PERSISTED_ACTION_KIND.REGENERATE_ASSISTANT]: [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST],
  [PERSISTED_ACTION_KIND.CONTINUE_ASSISTANT]: [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST],
  [PERSISTED_ACTION_KIND.RESEND_USER_MESSAGE]: [
    PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
    PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
  ],
  [PERSISTED_ACTION_KIND.EDIT_SAVE]: [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE],
  [PERSISTED_ACTION_KIND.EDIT_SAVE_AND_SUBMIT]: [
    PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
    PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
  ],
  [PERSISTED_ACTION_KIND.STOP_PARTIAL_ASSISTANT]: [PERSISTED_MUTATION_STEP_KIND.ABORT_SEND_PARTIAL_PERSIST],
  [PERSISTED_ACTION_KIND.STOP_PARTIAL_CONTINUATION]: [PERSISTED_MUTATION_STEP_KIND.ABORT_CONTINUATION_PARTIAL_PERSIST],
  [PERSISTED_ACTION_KIND.SAVE_ONLY_MESSAGE]: [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE],
};

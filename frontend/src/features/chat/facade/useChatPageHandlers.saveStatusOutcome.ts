import {
  createEditPersistedActionSavedResult,
  NOOP_NOTIFY_REASON,
  type NoopNotifyReason,
  PERSISTED_ACTION_KIND,
  type PersistedActionKind,
} from "@/features/chat/hooks/useChatPersistedActionOutcome";
import type { EditMessageResult } from "@/features/chat/messages/editing";
import type { PersistedActionStep } from "@/features/chat/persistence/evidence";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { MessageId } from "@/types/semantic-types.gen";
import type { applyPersistedActionOutcomeToSaveStatus } from "./persistedActionSaveStatus";

type SaveStatusOutcome = Parameters<typeof applyPersistedActionOutcomeToSaveStatus>[0]["outcome"];

export const editResultToSaveStatusOutcome = (result: EditMessageResult): SaveStatusOutcome | null => {
  if (result.status === "failed") {
    return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE, error: result.error };
  }
  if (result.status !== "saved" && result.status !== "saved-and-submitted") {
    return null;
  }
  if (result.saveStatus === "failed" || result.saveStatus === "aborted") {
    return { status: result.saveStatus };
  }
  const actionKind: PersistedActionKind =
    result.status === "saved-and-submitted"
      ? PERSISTED_ACTION_KIND.EDIT_SAVE_AND_SUBMIT
      : PERSISTED_ACTION_KIND.EDIT_SAVE;
  const fallbackExpectedMessageIdByStep =
    result.expectedMessageIdByStep ??
    ({ [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: result.messageId } as Partial<
      Record<PersistedActionStep, MessageId>
    >);
  return createEditPersistedActionSavedResult({
    actionKind,
    evidenceByStep: result.persistenceEvidenceByStep,
    fallbackEvidence: result.persistenceEvidence,
    expectedMessageIdByStep: fallbackExpectedMessageIdByStep,
    expectedDeletedSourceMessageIdByStep: result.expectedDeletedSourceMessageIdByStep,
  });
};

export const noopNotifyReasonMessage = (reason: NoopNotifyReason, t: (key: string) => string): string => {
  switch (reason) {
    case NOOP_NOTIFY_REASON.BUSY:
      return t("chat.failure.actionBusy");
    case NOOP_NOTIFY_REASON.REGENERATE_TARGET_NOT_ASSISTANT:
    case NOOP_NOTIFY_REASON.REGENERATE_NO_PARENT:
    case NOOP_NOTIFY_REASON.REGENERATE_PARENT_NOT_USER:
    case NOOP_NOTIFY_REASON.REGENERATE_EMPTY_BRANCH:
    case NOOP_NOTIFY_REASON.CONTINUE_PREPARE_FAILED:
      return t("chat.failure.actionUnavailable");
  }
};

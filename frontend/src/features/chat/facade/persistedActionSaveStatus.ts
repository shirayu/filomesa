import {
  type NoopNotifyReason,
  PERSISTED_ACTION_REQUIRED_STEPS,
  type PersistedMessageActionResult,
} from "@/features/chat/hooks/useChatPersistedActionOutcome";
import type { PersistedActionStep } from "@/features/chat/persistence/evidence";
import { publishChatSessionChanged } from "@/features/chat/sessions/chatSessionEvents";
import { CHAT_SESSION_CHANGED_MUTATION } from "@/services/crossTabEvents";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import type { ChatSaveStatusController } from "./chatSaveStatus";

export type PersistedActionSaveStatusClassification = "saved" | "unsaved" | "no-change";

const TARGET_BOUND_STEPS: ReadonlySet<PersistedActionStep> = new Set([
  PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
  PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
  PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST,
  PERSISTED_MUTATION_STEP_KIND.ABORT_SEND_PARTIAL_PERSIST,
  PERSISTED_MUTATION_STEP_KIND.ABORT_CONTINUATION_PARTIAL_PERSIST,
  PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
]);

export const classifyPersistedActionSaveStatus = ({
  outcome,
  isTempMode,
  currentSessionId,
}: {
  outcome: PersistedMessageActionResult | null | undefined;
  isTempMode: boolean;
  currentSessionId: SessionId | undefined;
}): PersistedActionSaveStatusClassification => {
  if (isTempMode || !outcome) {
    return "no-change";
  }
  if (!currentSessionId && (outcome.status !== "saved" || !outcome.sessionId)) {
    return "no-change";
  }
  if (outcome.status === "failed") {
    return "unsaved";
  }
  if (outcome.status !== "saved") {
    return "no-change";
  }
  const effectiveSessionId = outcome.sessionId ?? currentSessionId;
  if (!effectiveSessionId) {
    return "no-change";
  }
  const requiredSteps = PERSISTED_ACTION_REQUIRED_STEPS[outcome.actionKind];
  if (requiredSteps.length === 0) {
    return "unsaved";
  }
  const hasRequiredEvidence = requiredSteps.every((step) => {
    const evidence = outcome.evidenceByStep[step];
    if (
      !evidence ||
      evidence.kind === "canonical-revision-baton" ||
      evidence.sessionId !== effectiveSessionId ||
      evidence.step !== step
    ) {
      return false;
    }
    const expectedMessageId = outcome.expectedMessageIdByStep?.[step];
    if (TARGET_BOUND_STEPS.has(step) && (expectedMessageId === undefined || evidence.messageId == null)) {
      return false;
    }
    if (expectedMessageId !== undefined && evidence.messageId !== expectedMessageId) {
      return false;
    }
    const expectedDeletedSourceMessageId = outcome.expectedDeletedSourceMessageIdByStep?.[step];
    if (
      expectedDeletedSourceMessageId !== undefined &&
      evidence.deletedSourceMessageId !== expectedDeletedSourceMessageId
    ) {
      return false;
    }
    return true;
  });
  return hasRequiredEvidence ? "saved" : "unsaved";
};

export const applyPersistedActionOutcomeToSaveStatus = ({
  outcome,
  isTempMode,
  currentSessionId,
  saveStatusController,
  onNotifyRequired,
}: {
  outcome: PersistedMessageActionResult | null | undefined;
  isTempMode: boolean;
  currentSessionId: SessionId | undefined;
  saveStatusController: Pick<ChatSaveStatusController, "markSaved" | "markUnsaved">;
  onNotifyRequired?: (reason: NoopNotifyReason) => void;
}) => {
  if (outcome?.status === "noop" && outcome.notify) {
    onNotifyRequired?.(outcome.reason);
    return;
  }
  const classification = classifyPersistedActionSaveStatus({ outcome, isTempMode, currentSessionId });
  const savedSessionId = outcome?.status === "saved" ? (outcome.sessionId ?? currentSessionId) : currentSessionId;
  if (classification === "saved" && savedSessionId) {
    saveStatusController.markSaved();
    publishChatSessionChanged(savedSessionId, CHAT_SESSION_CHANGED_MUTATION.SAVED);
  } else if (classification === "unsaved") {
    saveStatusController.markUnsaved();
  }
};

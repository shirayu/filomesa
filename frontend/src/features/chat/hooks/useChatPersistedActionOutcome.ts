import type {
  ExistingSessionPersistenceEvidence,
  PersistedActionStep,
  PersistenceEvidence,
} from "@/features/chat/persistence/evidence";
import {
  createMutationResponsePersistenceEvidence,
  createStreamMetadataPersistenceEvidenceFromMutationEvidence,
} from "@/features/chat/persistence/evidence";
import { PERSISTED_MUTATION_STEP_KIND, type PersistedMutationStepKind } from "@/types/api/contracts.gen";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { createNonNotifyingNoopResult, type NoopNotifyReason } from "./useChatPersistedActionOutcome.noop";
import {
  type EvidenceByPersistedActionStep,
  type MessageIdByPersistedActionStep,
  PERSISTED_ACTION_KIND,
  type PersistedActionFailureStep,
  type PersistedActionKind,
} from "./useChatPersistedActionOutcome.types";
import type { StreamFinalState } from "./useChatStreaming.automation";

export {
  createNonNotifyingNoopResult,
  createNotifyingNoopResult,
  NOOP_NOTIFY_REASON,
  type NoopNotifyReason,
} from "./useChatPersistedActionOutcome.noop";
export type {
  EvidenceByPersistedActionStep,
  ExistingSessionPersistenceEvidence,
  MessageIdByPersistedActionStep,
  PersistedActionFailureStep,
  PersistedActionKind,
  PersistedActionStep,
  PersistenceEvidence,
} from "./useChatPersistedActionOutcome.types";
export { PERSISTED_ACTION_KIND, PERSISTED_ACTION_REQUIRED_STEPS } from "./useChatPersistedActionOutcome.types";

const STREAM_ACTION_MUTATION_STEP_MAP: Readonly<Record<PersistedActionKind, readonly PersistedMutationStepKind[]>> = {
  [PERSISTED_ACTION_KIND.SEND_MESSAGE]: [
    PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
    PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
  ],
  [PERSISTED_ACTION_KIND.REGENERATE_ASSISTANT]: [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST],
  [PERSISTED_ACTION_KIND.CONTINUE_ASSISTANT]: [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST],
  [PERSISTED_ACTION_KIND.RESEND_USER_MESSAGE]: [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST],
  [PERSISTED_ACTION_KIND.EDIT_SAVE_AND_SUBMIT]: [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST],
  [PERSISTED_ACTION_KIND.EDIT_SAVE]: [],
  [PERSISTED_ACTION_KIND.STOP_PARTIAL_ASSISTANT]: [],
  [PERSISTED_ACTION_KIND.STOP_PARTIAL_CONTINUATION]: [],
  [PERSISTED_ACTION_KIND.SAVE_ONLY_MESSAGE]: [],
};

export type PersistedMessageActionResult =
  | {
      status: "saved";
      actionKind: PersistedActionKind;
      evidenceByStep: EvidenceByPersistedActionStep;
      sessionId?: SessionId;
      expectedMessageIdByStep?: MessageIdByPersistedActionStep;
      expectedDeletedSourceMessageIdByStep?: MessageIdByPersistedActionStep;
    }
  | { status: "failed"; failedStep?: PersistedActionFailureStep; error?: unknown }
  | { status: "noop"; notify: false }
  | { status: "noop"; notify: true; reason: NoopNotifyReason }
  | { status: "aborted" };

export const createPersistedActionSavedResult = ({
  actionKind,
  evidenceByStep,
  sessionId,
  expectedMessageIdByStep,
  expectedDeletedSourceMessageIdByStep,
}: {
  actionKind: PersistedActionKind;
  evidenceByStep: EvidenceByPersistedActionStep;
  sessionId?: SessionId;
  expectedMessageIdByStep?: MessageIdByPersistedActionStep;
  expectedDeletedSourceMessageIdByStep?: MessageIdByPersistedActionStep;
}): PersistedMessageActionResult => ({
  status: "saved",
  actionKind,
  evidenceByStep,
  sessionId,
  expectedMessageIdByStep,
  expectedDeletedSourceMessageIdByStep,
});

export const createSaveOnlyMessageSavedResult = ({
  sessionId,
  revision,
  messageId,
}: {
  sessionId: SessionId;
  revision: Parameters<typeof createMutationResponsePersistenceEvidence>[0]["revision"];
  messageId: MessageId;
}): PersistedMessageActionResult =>
  createPersistedActionSavedResult({
    actionKind: PERSISTED_ACTION_KIND.SAVE_ONLY_MESSAGE,
    sessionId,
    evidenceByStep: {
      [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: createMutationResponsePersistenceEvidence({
        sessionId,
        revision,
        step: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
        messageId,
      }),
    },
    expectedMessageIdByStep: {
      [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: messageId,
    },
  });

const streamEvidenceByActionStep = ({
  actionKind,
  finalState,
}: {
  actionKind: PersistedActionKind;
  finalState: StreamFinalState | null;
}): EvidenceByPersistedActionStep => {
  const stepMap = STREAM_ACTION_MUTATION_STEP_MAP[actionKind] ?? [];
  const evidenceByStep: EvidenceByPersistedActionStep = {};
  for (const mutationStep of stepMap) {
    const evidence = finalState?.persistenceEvidenceByStep?.[mutationStep];
    if (evidence?.persisted_step_kind === mutationStep) {
      evidenceByStep[mutationStep] = createStreamMetadataPersistenceEvidenceFromMutationEvidence(evidence);
    }
  }
  return evidenceByStep;
};

const isPersistedActionStep = (value: string): value is PersistedActionStep =>
  Object.values(PERSISTED_MUTATION_STEP_KIND).some((step) => step === value);

const hasStreamRequiredEvidence = (
  actionKind: PersistedActionKind,
  evidenceByStep: EvidenceByPersistedActionStep,
): boolean => STREAM_ACTION_MUTATION_STEP_MAP[actionKind].every((step) => evidenceByStep[step]);

const normalizedExpectedMessageIdsForEvidence = (
  evidenceByStep: EvidenceByPersistedActionStep,
  expectedMessageIdByStep: MessageIdByPersistedActionStep | undefined,
  finalState: StreamFinalState | null,
): MessageIdByPersistedActionStep | null => {
  const normalizedExpectedMessageIdByStep: MessageIdByPersistedActionStep = {};
  for (const [step, evidence] of Object.entries(evidenceByStep)) {
    if (!isPersistedActionStep(step)) return null;
    const expectedMessageId = expectedMessageIdByStep?.[step];
    if (expectedMessageId === undefined) {
      return null;
    }
    if (evidence?.messageId === expectedMessageId) {
      normalizedExpectedMessageIdByStep[step] = expectedMessageId;
      continue;
    }
    const canonicalAssistantId = finalState?.assistantMessagePayload?.id;
    const isCanonicalAssistantReplacement =
      canonicalAssistantId !== undefined &&
      evidence?.messageId === canonicalAssistantId &&
      (step === PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST ||
        step === PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST);
    if (!isCanonicalAssistantReplacement || evidence.messageId === undefined || evidence.messageId === null) {
      return null;
    }
    normalizedExpectedMessageIdByStep[step] = evidence.messageId;
  }
  return normalizedExpectedMessageIdByStep;
};

export const streamFinalStateToPersistedActionResult = ({
  actionKind,
  finalState,
  failureStep,
  expectedMessageIdByStep,
  expectedDeletedSourceMessageIdByStep,
}: {
  actionKind: PersistedActionKind;
  finalState: StreamFinalState | null;
  failureStep?: PersistedActionFailureStep;
  expectedMessageIdByStep?: MessageIdByPersistedActionStep;
  expectedDeletedSourceMessageIdByStep?: MessageIdByPersistedActionStep;
}): PersistedMessageActionResult => {
  if (!finalState || finalState.streamStatus === "aborted") {
    return { status: "aborted" };
  }
  const isError = finalState.streamStatus === "error";
  if (isError && !finalState.persistenceEvidenceByStep) {
    return { status: "failed", failedStep: failureStep };
  }
  if (finalState.persistenceRequired && !finalState.persistenceEvidenceByStep) {
    return { status: "failed", failedStep: failureStep };
  }
  if (!finalState.persistenceRequired) {
    return createNonNotifyingNoopResult();
  }
  if (!finalState.persistenceEvidenceByStep) {
    return { status: "failed", failedStep: failureStep };
  }
  const evidenceByStep = streamEvidenceByActionStep({ actionKind, finalState });
  if (!hasStreamRequiredEvidence(actionKind, evidenceByStep)) {
    return { status: "failed", failedStep: failureStep };
  }
  const normalizedExpectedMessageIdByStep = normalizedExpectedMessageIdsForEvidence(
    evidenceByStep,
    expectedMessageIdByStep,
    finalState,
  );
  if (!normalizedExpectedMessageIdByStep) {
    return { status: "failed", failedStep: failureStep };
  }
  return createPersistedActionSavedResult({
    actionKind,
    evidenceByStep,
    expectedMessageIdByStep: normalizedExpectedMessageIdByStep,
    // A failed continuation keeps its source, so there is no deletion to prove.
    expectedDeletedSourceMessageIdByStep: isError ? undefined : expectedDeletedSourceMessageIdByStep,
  });
};

export const createResendUserMessageSavedResult = ({
  resendEvidence,
  streamOutcome,
  expectedResentUserMessageId,
}: {
  resendEvidence: ExistingSessionPersistenceEvidence | undefined;
  streamOutcome: PersistedMessageActionResult;
  expectedResentUserMessageId: MessageId | null | undefined;
}): PersistedMessageActionResult => {
  if (streamOutcome.status !== "saved") {
    return streamOutcome;
  }
  if (!resendEvidence || !expectedResentUserMessageId || resendEvidence.messageId !== expectedResentUserMessageId) {
    return { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST };
  }
  return createPersistedActionSavedResult({
    actionKind: PERSISTED_ACTION_KIND.RESEND_USER_MESSAGE,
    evidenceByStep: {
      [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: resendEvidence,
      ...streamOutcome.evidenceByStep,
    },
    expectedMessageIdByStep: {
      [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: expectedResentUserMessageId,
      ...streamOutcome.expectedMessageIdByStep,
    },
  });
};

export const createEditPersistedActionSavedResult = ({
  actionKind,
  evidenceByStep,
  fallbackEvidence,
  expectedMessageIdByStep,
  expectedDeletedSourceMessageIdByStep,
}: {
  actionKind: Extract<
    PersistedActionKind,
    typeof PERSISTED_ACTION_KIND.EDIT_SAVE | typeof PERSISTED_ACTION_KIND.EDIT_SAVE_AND_SUBMIT
  >;
  evidenceByStep: EvidenceByPersistedActionStep | undefined;
  fallbackEvidence: PersistenceEvidence | undefined;
  expectedMessageIdByStep: MessageIdByPersistedActionStep | undefined;
  expectedDeletedSourceMessageIdByStep: MessageIdByPersistedActionStep | undefined;
}): PersistedMessageActionResult =>
  evidenceByStep
    ? createPersistedActionSavedResult({
        actionKind,
        evidenceByStep,
        expectedMessageIdByStep,
        expectedDeletedSourceMessageIdByStep,
      })
    : fallbackEvidence && fallbackEvidence.kind !== "not-required"
      ? createPersistedActionSavedResult({
          actionKind,
          evidenceByStep: { [fallbackEvidence.step]: fallbackEvidence },
          expectedMessageIdByStep,
          expectedDeletedSourceMessageIdByStep,
        })
      : { status: "failed", failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE };

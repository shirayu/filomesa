import { describe, expect, it } from "vitest";
import { createMutationResponsePersistenceEvidence } from "@/features/chat/persistence/evidence";
import { buildStreamPersistedStepEvidence } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { classifyPersistedActionSaveStatus } from "../facade/persistedActionSaveStatus";
import {
  createResendUserMessageSavedResult,
  streamFinalStateToPersistedActionResult,
} from "./useChatPersistedActionOutcome";
import type { StreamFinalState } from "./useChatStreaming.automation";

const finishedState = {
  finalContent: "Done",
  finalReasoning: "",
  streamStatus: "finished",
  streamErrorMessage: null,
  persistenceRequired: true,
  assistantMessagePayload: null,
} satisfies Omit<StreamFinalState, "streamStatus"> & { streamStatus: "finished" };

const assistantPersistEvidence = (messageId: string) =>
  buildStreamPersistedStepEvidence({
    step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    sessionId: buildSessionId("session-1"),
    sessionRevision: trustedSessionRevision(2),
    messageId: buildMessageId(messageId),
  });

describe("streamFinalStateToPersistedActionResult", () => {
  it("proves a failed answer saved by the backend, without expecting its continuation source to be deleted", () => {
    const messageId = buildMessageId("failed-continuation");
    const step = PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST;
    const result = streamFinalStateToPersistedActionResult({
      actionKind: "continue-assistant",
      finalState: {
        ...finishedState,
        streamStatus: "error",
        persistenceEvidenceByStep: {
          [step]: buildStreamPersistedStepEvidence({
            step,
            sessionId: buildSessionId("session-1"),
            sessionRevision: trustedSessionRevision(2),
            messageId,
          }),
        },
      },
      failureStep: step,
      expectedMessageIdByStep: { [step]: messageId },
      expectedDeletedSourceMessageIdByStep: { [step]: buildMessageId("source") },
    });

    expect(
      classifyPersistedActionSaveStatus({
        outcome: result,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("saved");
  });

  it("leaves a failure without saved evidence unsaved", () => {
    const step = PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST;
    expect(
      streamFinalStateToPersistedActionResult({
        actionKind: "regenerate-assistant",
        finalState: { ...finishedState, streamStatus: "error", persistenceRequired: false },
        failureStep: step,
      }),
    ).toEqual({ status: "failed", failedStep: step });
  });

  it("accepts assistant evidence bound to the canonical stream payload id", () => {
    const result = streamFinalStateToPersistedActionResult({
      actionKind: "regenerate-assistant",
      finalState: {
        ...finishedState,
        assistantMessagePayload: {
          id: buildMessageId("assistant-canonical"),
          role: "assistant",
          text_content: "Done",
          parts: [{ type: "text", text: "Done" }],
        },
        persistenceEvidenceByStep: {
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: assistantPersistEvidence(
            buildMessageId("assistant-canonical"),
          ),
        },
      },
      failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
      expectedMessageIdByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildMessageId("assistant-optimistic"),
      },
    });

    expect(result).toMatchObject({
      status: "saved",
      evidenceByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: {
          messageId: buildMessageId("assistant-canonical"),
        },
      },
      expectedMessageIdByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildMessageId("assistant-canonical"),
      },
    });
    expect(
      classifyPersistedActionSaveStatus({
        outcome: result,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("saved");
  });

  it("rejects assistant evidence whose id matches neither the expected nor the canonical payload id", () => {
    const result = streamFinalStateToPersistedActionResult({
      actionKind: "regenerate-assistant",
      finalState: {
        ...finishedState,
        assistantMessagePayload: {
          id: buildMessageId("assistant-canonical"),
          role: "assistant",
          text_content: "Done",
          parts: [{ type: "text", text: "Done" }],
        },
        persistenceEvidenceByStep: {
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: assistantPersistEvidence("assistant-unrelated"),
        },
      },
      failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
      expectedMessageIdByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildMessageId("assistant-optimistic"),
      },
    });

    expect(result).toEqual({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    });
    expect(
      classifyPersistedActionSaveStatus({
        outcome: result,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("unsaved");
  });

  it("rejects stream evidence when the map key and embedded persisted step differ", () => {
    const result = streamFinalStateToPersistedActionResult({
      actionKind: "regenerate-assistant",
      finalState: {
        ...finishedState,
        persistenceEvidenceByStep: {
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
            step: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
            sessionId: buildSessionId("session-1"),
            sessionRevision: trustedSessionRevision(2),
            messageId: buildMessageId("assistant-1"),
          }),
        },
      },
      failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
      expectedMessageIdByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildMessageId("assistant-1"),
      },
    });

    expect(result).toEqual({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    });
  });
});

describe("createResendUserMessageSavedResult", () => {
  const savedStreamOutcome = () =>
    streamFinalStateToPersistedActionResult({
      actionKind: "resend-user-message",
      finalState: {
        ...finishedState,
        persistenceEvidenceByStep: {
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: assistantPersistEvidence("assistant-1"),
        },
      },
      failureStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
      expectedMessageIdByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildMessageId("assistant-1"),
      },
    });

  it("keeps the user-message step bound to the canonical resent user id", () => {
    const result = createResendUserMessageSavedResult({
      resendEvidence: createMutationResponsePersistenceEvidence({
        sessionId: buildSessionId("session-1"),
        revision: trustedSessionRevision(2),
        step: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
        messageId: buildMessageId("user-canonical"),
      }),
      streamOutcome: savedStreamOutcome(),
      expectedResentUserMessageId: buildMessageId("user-canonical"),
    });

    expect(result).toMatchObject({
      status: "saved",
      expectedMessageIdByStep: {
        [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: buildMessageId("user-canonical"),
      },
    });
    expect(
      classifyPersistedActionSaveStatus({
        outcome: result,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("saved");
  });

  it("rejects user-message evidence that does not match the canonical resent user id", () => {
    const result = createResendUserMessageSavedResult({
      resendEvidence: createMutationResponsePersistenceEvidence({
        sessionId: buildSessionId("session-1"),
        revision: trustedSessionRevision(2),
        step: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
        messageId: buildMessageId("user-other"),
      }),
      streamOutcome: savedStreamOutcome(),
      expectedResentUserMessageId: buildMessageId("user-canonical"),
    });

    expect(result).toEqual({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
    });
    expect(
      classifyPersistedActionSaveStatus({
        outcome: result,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("unsaved");
  });
});

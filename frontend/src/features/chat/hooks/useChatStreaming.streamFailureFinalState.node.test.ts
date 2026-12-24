import { describe, expect, it } from "vitest";
import { buildStreamPersistedStepEvidence } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { createTelemetryDraft } from "./useChatStreaming.streamExecution.helpers";
import { classifyStreamFailure } from "./useChatStreaming.streamFailureClassification";
import { buildStreamFailureFinalState } from "./useChatStreaming.streamFailureFinalState";

const canonicalId = buildMessageId("canonical");
const optimisticId = buildMessageId("optimistic");
const evidenceByStep = {
  [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
    step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    sessionId: buildSessionId("session-1"),
    sessionRevision: trustedSessionRevision(2),
    messageId: canonicalId,
  }),
};

const buildFinalState = (persistedFailure: boolean) =>
  buildStreamFailureFinalState({
    error: new Error("provider failed"),
    classification: classifyStreamFailure({
      streamError: new Error("provider failed"),
      persistedFailure,
      isOnlyRecord: false,
      wasAborted: false,
      abortPolicy: "commit-partial",
      partialContent: "partial",
      partialReasoning: "",
    }),
    telemetryDraft: createTelemetryDraft(),
    accumulatedData: { persisted_message: { id: canonicalId }, evidence_by_step: evidenceByStep },
    assistantMessageId: optimisticId,
    streamErrorMessage: "provider failed",
    partialContent: "partial",
    partialReasoning: "",
  });

describe("buildStreamFailureFinalState", () => {
  it("carries the canonical id and save evidence only for a persisted failure", () => {
    expect(buildFinalState(true)).toMatchObject({
      streamStatus: "error",
      persistenceRequired: true,
      persistenceEvidenceByStep: evidenceByStep,
      assistantMessagePayload: { id: canonicalId },
    });
    expect(buildFinalState(false)).toMatchObject({
      streamStatus: "error",
      persistenceRequired: false,
      persistenceEvidenceByStep: undefined,
      assistantMessagePayload: { id: optimisticId },
    });
  });
});

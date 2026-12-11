import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { MessageId } from "@/types/semantic-types.gen";
import type { StreamingGenerationData } from "./useChatStreaming";
import type { StreamFinalState } from "./useChatStreaming.automation";
import type { StreamTelemetryDraft } from "./useChatStreaming.loop";
import { applyAbortTelemetry, buildAbortParts, buildAbortTelemetry } from "./useChatStreaming.streamExecution.helpers";
import type { StreamFailureClassification } from "./useChatStreaming.streamFailureClassification";

const buildPartialPartsSafely = (
  error: unknown,
  telemetryDraft: StreamTelemetryDraft,
  accumulatedData: StreamingGenerationData,
  partialContent: string,
  partialReasoning: string,
): Array<Record<string, unknown>> => {
  try {
    const abortTelemetry = buildAbortTelemetry(error, telemetryDraft, partialContent, partialReasoning);
    applyAbortTelemetry(accumulatedData, abortTelemetry);
    return buildAbortParts(abortTelemetry, partialContent, partialReasoning);
  } catch (abortProcessingError) {
    console.error("Failed to build abort telemetry/parts:", abortProcessingError);
    return [
      ...(partialReasoning ? [{ type: "reasoning", thinking: partialReasoning }] : []),
      { type: "text", text: partialContent },
    ];
  }
};

export const buildStreamFailureFinalState = (input: {
  error: unknown;
  classification: StreamFailureClassification;
  telemetryDraft: StreamTelemetryDraft;
  accumulatedData: StreamingGenerationData;
  assistantMessageId: MessageId;
  streamErrorMessage: string | null;
  partialContent: string;
  partialReasoning: string;
}): StreamFinalState => {
  const shouldBuildAssistantPayload = input.classification.terminalAction.shouldBuildWorkflowMessage;
  const parts = shouldBuildAssistantPayload
    ? buildPartialPartsSafely(
        input.error,
        input.telemetryDraft,
        input.accumulatedData,
        input.partialContent,
        input.partialReasoning,
      )
    : [];
  return {
    finalContent: input.partialContent,
    finalReasoning: input.partialReasoning,
    streamStatus: input.classification.streamStatus,
    streamErrorMessage: input.streamErrorMessage,
    persistenceRequired: false,
    assistantMessagePayload: shouldBuildAssistantPayload
      ? { id: input.assistantMessageId, role: MESSAGE_ROLE.ASSISTANT, text_content: input.partialContent, parts }
      : null,
  };
};

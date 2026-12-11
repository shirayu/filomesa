import { isSessionRevisionConflictError } from "@/features/chat/sessions/chatSaveCoordinator";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import { StreamingProtocolError } from "../streaming/chatStream.errors";
import type { StreamingGenerationData, StreamOptions } from "./useChatStreaming";
import { isStreamIdleTimeoutError } from "./useChatStreaming.loop";

export type StreamFailureTerminalStatus = "error" | "aborted";

export type StreamFailureAssistantAction = "remove" | "finalize-partial" | "finalize-aborted-partial";

export type LocalActionFailureDisposition = "none" | "retain-until-history-apply" | "clear-definitive-failure";

export type StreamFailureKind =
  | "provider-or-transport-failure"
  | "pre-start-persistence-failure"
  | "persistence-conflict-after-content"
  | "commit-partial-abort"
  | "discard-partial-abort";

export interface StreamFailureClassification {
  kind: StreamFailureKind;
  streamStatus: StreamFailureTerminalStatus;
  terminalAction: {
    assistantAction: StreamFailureAssistantAction;
    shouldNotifyError: boolean;
    shouldBuildWorkflowMessage: boolean;
  };
  localActionFailureDisposition: LocalActionFailureDisposition;
  shouldRecoverSessionRevision: boolean;
}

const hasGeneratedPartial = (partialContent: string, partialReasoning: string): boolean =>
  partialContent.length > 0 || partialReasoning.length > 0;

export const classifyStreamFailure = (input: {
  streamError: unknown;
  wasAborted: boolean;
  abortPolicy: "commit-partial" | "discard-partial";
  partialContent: string;
  partialReasoning: string;
  hasNewContent?: boolean;
}): StreamFailureClassification => {
  const hasPartial = input.hasNewContent ?? hasGeneratedPartial(input.partialContent, input.partialReasoning);
  if (input.wasAborted) {
    const shouldRecoverSessionRevision = input.abortPolicy !== "discard-partial" && hasPartial;
    return {
      kind: input.abortPolicy === "discard-partial" ? "discard-partial-abort" : "commit-partial-abort",
      streamStatus: "aborted",
      terminalAction:
        input.abortPolicy === "discard-partial"
          ? { assistantAction: "remove", shouldNotifyError: false, shouldBuildWorkflowMessage: false }
          : { assistantAction: "finalize-aborted-partial", shouldNotifyError: false, shouldBuildWorkflowMessage: true },
      localActionFailureDisposition:
        input.abortPolicy === "discard-partial" ? "clear-definitive-failure" : "retain-until-history-apply",
      shouldRecoverSessionRevision,
    };
  }

  if (isSessionRevisionConflictError(input.streamError)) {
    if (hasPartial) {
      return {
        kind: "persistence-conflict-after-content",
        streamStatus: "error",
        terminalAction: {
          assistantAction: "finalize-partial",
          shouldNotifyError: true,
          shouldBuildWorkflowMessage: true,
        },
        localActionFailureDisposition: "retain-until-history-apply",
        shouldRecoverSessionRevision: false,
      };
    }
    return {
      kind: "pre-start-persistence-failure",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "remove",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: false,
      },
      localActionFailureDisposition: "none",
      shouldRecoverSessionRevision: false,
    };
  }

  if (input.streamError instanceof StreamingProtocolError) {
    return {
      kind: "provider-or-transport-failure",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "remove",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: false,
      },
      localActionFailureDisposition: "retain-until-history-apply",
      shouldRecoverSessionRevision: false,
    };
  }

  if (hasPartial) {
    return {
      kind: "provider-or-transport-failure",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "finalize-partial",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: true,
      },
      localActionFailureDisposition: "retain-until-history-apply",
      shouldRecoverSessionRevision: false,
    };
  }

  return {
    kind: "provider-or-transport-failure",
    streamStatus: "error",
    terminalAction: {
      assistantAction: "remove",
      shouldNotifyError: true,
      shouldBuildWorkflowMessage: false,
    },
    localActionFailureDisposition: "retain-until-history-apply",
    shouldRecoverSessionRevision: false,
  };
};

export const classifyStreamFailureForExecution = (input: {
  streamError: unknown;
  abortController: AbortController;
  abortPolicy: StreamOptions["abortPolicy"];
  partialContent: string;
  partialReasoning: string;
  hasNewContent?: boolean;
}): StreamFailureClassification =>
  classifyStreamFailure({
    streamError: input.streamError,
    wasAborted: input.abortController.signal.aborted && !isStreamIdleTimeoutError(input.streamError),
    abortPolicy: input.abortPolicy ?? "commit-partial",
    partialContent: input.partialContent,
    partialReasoning: input.partialReasoning,
    hasNewContent: input.hasNewContent,
  });

export const applyClassifiedFailureData = (
  accumulatedData: StreamingGenerationData,
  classification: StreamFailureClassification,
  partialContent: string,
  partialReasoning: string,
): void => {
  accumulatedData.final_content = partialContent;
  accumulatedData.final_reasoning = partialReasoning;
  if (classification.terminalAction.assistantAction !== "finalize-aborted-partial") return;
  accumulatedData.generation_result = {
    ...accumulatedData.generation_result,
    finish_reason: FINISH_REASON.ABORTED,
  };
};

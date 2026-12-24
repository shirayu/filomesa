import { isSessionRevisionConflictError } from "@/features/chat/sessions/chatSaveCoordinator";
import { FINISH_REASON } from "@/types/api/contracts.gen";
import { StreamingProtocolError } from "../streaming/chatStream.errors";
import { toClientReportedFailure } from "./clientReportedFailure";
import type { StreamingGenerationData, StreamOptions } from "./useChatStreaming";
import { isStreamIdleTimeoutError } from "./useChatStreaming.loop";

export type StreamFailureTerminalStatus = "error" | "aborted";

export type StreamFailureAssistantAction =
  "remove" | "finalize-partial" | "finalize-aborted-partial" | "adopt-persisted";

export type LocalActionFailureDisposition = "none" | "retain-until-history-apply" | "clear-definitive-failure";

export type StreamFailureKind =
  | "persisted-failure"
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

const classifyAbort = (
  abortPolicy: "commit-partial" | "discard-partial",
  hasPartial: boolean,
): StreamFailureClassification => {
  const shouldRecoverSessionRevision = abortPolicy !== "discard-partial" && hasPartial;
  return {
    kind: abortPolicy === "discard-partial" ? "discard-partial-abort" : "commit-partial-abort",
    streamStatus: "aborted",
    terminalAction:
      abortPolicy === "discard-partial"
        ? { assistantAction: "remove", shouldNotifyError: false, shouldBuildWorkflowMessage: false }
        : { assistantAction: "finalize-aborted-partial", shouldNotifyError: false, shouldBuildWorkflowMessage: true },
    localActionFailureDisposition:
      abortPolicy === "discard-partial" ? "clear-definitive-failure" : "retain-until-history-apply",
    shouldRecoverSessionRevision,
  };
};

/** The backend reports a failed answer it saved before the error frame; nothing else proves the save. */
const hasPersistedFailure = (data: StreamingGenerationData): boolean =>
  Boolean(data.persisted_message && data.persisted_chat_message?.generation_result?.failure);

export const classifyStreamFailure = (input: {
  streamError: unknown;
  persistedFailure: boolean;
  /** The stream had started and no session exists, so this page holds the only record of the failure. */
  isOnlyRecord: boolean;
  wasAborted: boolean;
  abortPolicy: "commit-partial" | "discard-partial";
  partialContent: string;
  partialReasoning: string;
  hasNewContent?: boolean;
}): StreamFailureClassification => {
  const hasPartial = input.hasNewContent ?? hasGeneratedPartial(input.partialContent, input.partialReasoning);
  // The save already decided the outcome, so a later stop or transport error cannot reclassify it.
  if (input.persistedFailure && !(input.wasAborted && input.abortPolicy === "discard-partial")) {
    return {
      kind: "persisted-failure",
      streamStatus: "error",
      terminalAction: {
        assistantAction: "adopt-persisted",
        shouldNotifyError: true,
        shouldBuildWorkflowMessage: hasPartial,
      },
      localActionFailureDisposition: "retain-until-history-apply",
      shouldRecoverSessionRevision: false,
    };
  }
  if (input.wasAborted) return classifyAbort(input.abortPolicy, hasPartial);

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

  // A malformed frame makes the received output untrustworthy, so none of it is retained.
  const isTrustworthy = !(input.streamError instanceof StreamingProtocolError);
  const retainsAnswer = isTrustworthy && (hasPartial || input.isOnlyRecord);
  return {
    kind: "provider-or-transport-failure",
    streamStatus: "error",
    terminalAction: {
      assistantAction: retainsAnswer ? "finalize-partial" : "remove",
      shouldNotifyError: true,
      shouldBuildWorkflowMessage: isTrustworthy && hasPartial,
    },
    localActionFailureDisposition: "retain-until-history-apply",
    shouldRecoverSessionRevision: false,
  };
};

export const classifyStreamFailureForExecution = (input: {
  streamError: unknown;
  accumulatedData: StreamingGenerationData;
  isOnlyRecord: boolean;
  abortController: AbortController;
  abortPolicy: StreamOptions["abortPolicy"];
  partialContent: string;
  partialReasoning: string;
  hasNewContent?: boolean;
}): StreamFailureClassification =>
  classifyStreamFailure({
    streamError: input.streamError,
    persistedFailure: hasPersistedFailure(input.accumulatedData),
    isOnlyRecord: input.isOnlyRecord,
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
  streamError: unknown,
  isOnlyRecord: boolean,
): void => {
  accumulatedData.final_content = partialContent;
  accumulatedData.final_reasoning = partialReasoning;
  if (isOnlyRecord && classification.terminalAction.assistantAction === "finalize-partial") {
    accumulatedData.generation_result = {
      ...accumulatedData.generation_result,
      failure: toClientReportedFailure(streamError),
    };
  }
  if (classification.terminalAction.assistantAction !== "finalize-aborted-partial") return;
  accumulatedData.generation_result = {
    ...accumulatedData.generation_result,
    finish_reason: FINISH_REASON.ABORTED,
  };
};

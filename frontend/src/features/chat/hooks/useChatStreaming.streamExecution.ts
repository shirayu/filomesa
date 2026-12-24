import type { AutomationGuardStore } from "@/features/chat/automation/guards";
import type { StreamAutomationRuntime } from "@/features/chat/automation/streamRuntime";
import type { BeforeStreamStartTriggerEvent } from "@/features/chat/automation/types";
import {
  commitRevisionFromStreamMetadata,
  runPersistedSessionStreamStart,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { FINISH_REASON, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { SessionRevision } from "@/types/semantic-types.gen";
import { resolveStreamPayload } from "../services/requestResolver";
import type { StreamingCallbacks, StreamingGenerationData, StreamOptions } from "./useChatStreaming";
import type { StreamAutomationFlags, StreamFinalState } from "./useChatStreaming.automation";
import type { PauseState } from "./useChatStreaming.control";
import type { OperationErrorNormalizer } from "./useChatStreaming.errors";
import {
  createInitialGenerationData,
  handleStreamError,
  resolveInitialContextSelection,
} from "./useChatStreaming.lifecycle";
import type { StreamTelemetryDraft } from "./useChatStreaming.loop";
import { processStreamLoop, StreamLoopExecutionError } from "./useChatStreaming.loop";
import {
  createStreamForExpectedRevision,
  recoverAbortedSessionRevisionForFinalState,
  recoverAbortedSessionRevisionValue,
} from "./useChatStreaming.revisionGateway";
import {
  applyFinalTelemetry,
  buildMessageParts,
  createChunkProcessedHandler,
  createFinalStreamPersistenceEvidence,
  createTelemetryDraft,
  finalizeTelemetryDraft,
  resolveStreamFailurePayload,
} from "./useChatStreaming.streamExecution.helpers";
import {
  applyClassifiedFailureData,
  classifyStreamFailureForExecution,
} from "./useChatStreaming.streamFailureClassification";
import { buildStreamFailureFinalState } from "./useChatStreaming.streamFailureFinalState";

const executeResolvedStream = async (input: {
  options: StreamOptions;
  callbacks: StreamingCallbacks;
  abortController: AbortController;
  pauseState: PauseState;
  extractErrorMessage: (error: unknown, message: string) => unknown;
  runtimeRef: React.MutableRefObject<StreamAutomationRuntime | null>;
  automationFlags: StreamAutomationFlags;
  beforeStreamStartEvent: BeforeStreamStartTriggerEvent;
  accumulatedData: StreamingGenerationData;
  telemetryDraft: StreamTelemetryDraft;
  guardStore: AutomationGuardStore;
}): Promise<StreamFinalState> => {
  const { options, callbacks, abortController, pauseState, extractErrorMessage, runtimeRef, automationFlags } = input;
  const {
    selectedModel,
    assistantMessageId,
    regeneratingSourceMessageId,
    initialContent,
    continuationSourceMessageId,
  } = options;

  const {
    effectiveChatParams,
    effectiveChatPromptConfig,
    providerRequestOptions,
    effectiveRequestMessages,
    contextSelection,
    requestMessagesMode,
    requestMessagesMutationStartIndex,
    automationRequestMessagesDelta,
  } = await resolveStreamPayload({ ...options, guardStore: input.guardStore }, input.beforeStreamStartEvent);
  Object.assign(
    input.accumulatedData,
    createInitialGenerationData(
      selectedModel,
      effectiveChatParams,
      effectiveChatPromptConfig,
      providerRequestOptions,
      resolveInitialContextSelection(options.sessionId, contextSelection),
    ),
  );

  // Initialize the stream buffer with the reserved answer part ID so finishStreamingUpdate
  // can build parts with matching IDs for telemetry reference consistency.
  callbacks.onInitializeStreamBuffer(assistantMessageId, input.telemetryDraft.answerPartId, initialContent ?? "");

  const handleChunkProcessed = createChunkProcessedHandler(runtimeRef, automationFlags, {
    selectedModel,
    chatParams: effectiveChatParams,
    chatPromptConfig: effectiveChatPromptConfig,
    assistantMessageId,
    regeneratingSourceMessageId,
    continuationSourceMessageId,
  });
  const executeStreamLifecycle = async (expectedRevision?: SessionRevision): Promise<StreamFinalState> => {
    // lint: closed-contract-boundary-exempt - createStreamForExpectedRevision re-validates via chatStream's parseWireModelId boundary
    const stream = await createStreamForExpectedRevision({
      options,
      selectedModel: selectedModel ?? "",
      effectiveChatParams,
      effectiveChatPromptConfig,
      providerRequestOptions,
      effectiveRequestMessages,
      requestMessagesMode,
      requestMessagesMutationStartIndex,
      automationRequestMessagesDelta,
      assistantMessageId,
      continuationSourceMessageId,
      abortSignal: abortController.signal,
      expectedRevision,
    });
    const { content, reasoningText, wasAborted } = await processStreamLoop(
      stream,
      abortController,
      callbacks,
      assistantMessageId,
      initialContent ?? "",
      continuationSourceMessageId ? (initialContent ?? "") : null,
      "",
      input.accumulatedData,
      extractErrorMessage,
      pauseState,
      input.telemetryDraft,
      handleChunkProcessed,
    );

    if (wasAborted && !input.accumulatedData.generation_result?.finish_reason) {
      input.accumulatedData.generation_result = {
        ...input.accumulatedData.generation_result,
        finish_reason: FINISH_REASON.ABORTED,
      };
    }

    const completedAt = new Date().toISOString();
    const finalTelemetry = finalizeTelemetryDraft(input.telemetryDraft, content, reasoningText, completedAt);
    applyFinalTelemetry(input.accumulatedData, finalTelemetry);
    input.accumulatedData.final_content = content;
    input.accumulatedData.final_reasoning = reasoningText;
    callbacks.onFinish(assistantMessageId, input.accumulatedData);
    const persistenceEvidence = createFinalStreamPersistenceEvidence({
      options,
      sessionRevision: input.accumulatedData.session_revision,
      persistedMessage: input.accumulatedData.persisted_message,
      persistenceEvidence: input.accumulatedData.persistence_evidence,
      evidenceByStep: input.accumulatedData.evidence_by_step,
    });
    if (options.sessionId) {
      commitRevisionFromStreamMetadata(options.sessionId, input.accumulatedData.session_revision);
    }

    const parts = buildMessageParts(
      content,
      reasoningText,
      finalTelemetry.answerPartId,
      finalTelemetry.reasoningPartId,
    );
    const assistantPayloadId = input.accumulatedData.persisted_message?.id ?? assistantMessageId;
    return {
      finalContent: content,
      finalReasoning: reasoningText,
      streamStatus: wasAborted ? "aborted" : "finished",
      streamErrorMessage: null,
      persistenceRequired: Boolean(options.sessionId),
      persistenceEvidence,
      persistenceEvidenceByStep: input.accumulatedData.evidence_by_step ?? undefined,
      assistantMessagePayload: {
        id: assistantPayloadId,
        role: MESSAGE_ROLE.ASSISTANT,
        text_content: content,
        parts,
      },
    };
  };

  if (!options.sessionId) {
    return executeStreamLifecycle();
  }
  const persistedSessionId = options.sessionId;
  const recoverSessionRevision = callbacks.recoverSessionRevision;
  return runPersistedSessionStreamStart(
    persistedSessionId,
    executeStreamLifecycle,
    recoverSessionRevision ? () => recoverSessionRevision(persistedSessionId) : undefined,
    async (error) => {
      // A persisted provider failure reports its new revision before the error frame. Committing it here,
      // inside the session queue, keeps the next mutation from starting against the pre-failure revision.
      commitRevisionFromStreamMetadata(persistedSessionId, input.accumulatedData.session_revision);
      const { partialContent, partialReasoning, streamError, hasNewContent } = resolveStreamFailurePayload(
        error,
        initialContent,
      );
      const classification = classifyStreamFailureForExecution({
        streamError,
        accumulatedData: input.accumulatedData,
        isOnlyRecord: false,
        abortController,
        abortPolicy: options.abortPolicy ?? "commit-partial",
        partialContent,
        partialReasoning,
        hasNewContent,
      });
      return recoverAbortedSessionRevisionValue({
        options,
        callbacks,
        streamStatus: classification.shouldRecoverSessionRevision ? classification.streamStatus : "error",
        partialContent,
        partialReasoning,
      });
    },
  );
};

export const executeStreamWithErrorHandling = async (input: {
  options: StreamOptions;
  callbacks: StreamingCallbacks;
  abortController: AbortController;
  pauseState: PauseState;
  extractErrorMessage: (error: unknown, message: string) => unknown;
  runtimeRef: React.MutableRefObject<StreamAutomationRuntime | null>;
  automationFlags: StreamAutomationFlags;
  beforeStreamStartEvent: BeforeStreamStartTriggerEvent;
  t: (key: string) => string;
  normalizeError: OperationErrorNormalizer;
  guardStore: AutomationGuardStore;
}): Promise<{
  accumulatedData: StreamingGenerationData;
  finalState: StreamFinalState;
}> => {
  const accumulatedData = createInitialGenerationData(
    input.options.selectedModel,
    input.options.chatParams,
    input.options.chatPromptConfig,
    input.options.providerRequestOptions,
  );
  const telemetryDraft = createTelemetryDraft();

  try {
    const finalState = await executeResolvedStream({ ...input, accumulatedData, telemetryDraft });
    return { accumulatedData, finalState };
  } catch (error: unknown) {
    const { partialContent, partialReasoning, streamError, streamErrorMessage, hasNewContent } =
      resolveStreamFailurePayload(error, input.options.initialContent);
    const isOnlyRecord = !input.options.sessionId && error instanceof StreamLoopExecutionError;
    const classification = classifyStreamFailureForExecution({
      streamError,
      accumulatedData,
      isOnlyRecord,
      abortController: input.abortController,
      abortPolicy: input.options.abortPolicy ?? "commit-partial",
      partialContent,
      partialReasoning,
      hasNewContent,
    });
    const finalState = buildStreamFailureFinalState({
      error,
      classification,
      telemetryDraft,
      accumulatedData,
      assistantMessageId: input.options.assistantMessageId,
      streamErrorMessage,
      partialContent,
      partialReasoning,
    });
    applyClassifiedFailureData(
      accumulatedData,
      classification,
      partialContent,
      partialReasoning,
      streamError,
      isOnlyRecord,
    );
    if (!input.options.sessionId && classification.shouldRecoverSessionRevision) {
      await recoverAbortedSessionRevisionForFinalState({
        options: input.options,
        callbacks: input.callbacks,
        streamStatus: classification.streamStatus,
        partialContent,
        partialReasoning,
      });
    }
    handleStreamError(
      streamError,
      classification,
      input.callbacks,
      input.options.assistantMessageId,
      input.options.regeneratingSourceMessageId,
      accumulatedData,
      input.t,
      input.normalizeError,
    );
    return { accumulatedData, finalState };
  }
};

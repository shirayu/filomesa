import { v4 as uuidv4 } from "uuid";
import { processStreamChunk } from "@/features/chat/streaming/chatStream";
import { type MessageId, parsePartId } from "@/types/semantic-types.gen";
import type { StreamingCallbacks, StreamingGenerationData } from "./useChatStreaming";
import { mergeContinuationContent } from "./useChatStreaming.continuationContent";
import type { ChunkProcessedResult, StreamTelemetryDraft } from "./useChatStreaming.loop";
import { StreamLoopExecutionError } from "./useChatStreaming.loop";

const normalizeProviderContent = (
  rawProviderContent: string,
  continuationPrefix: string | null,
  initialContent: string,
): string => {
  if (continuationPrefix !== null) {
    return mergeContinuationContent(continuationPrefix, rawProviderContent);
  }
  return `${initialContent}${rawProviderContent}`;
};

const updateModelLoadingState = (
  result: ReturnType<typeof processStreamChunk>,
  callbacks: StreamingCallbacks,
): void => {
  if (result.modelLoading) {
    callbacks.onModelLoading?.(result.modelLoading);
  }
  if (result.content !== null || result.reasoningContent !== null) {
    callbacks.onModelLoading?.(null);
  }
};

export const applyProcessedChunk = (
  chunk: unknown,
  callbacks: StreamingCallbacks,
  assistantMessageId: MessageId,
  accumulatedData: StreamingGenerationData,
  content: string,
  initialContent: string,
  rawProviderContent: string,
  rawProviderReasoning: string,
  continuationPrefix: string | null,
  reasoningText: string,
): {
  content: string;
  rawProviderContent: string;
  rawProviderReasoning: string;
  reasoningText: string;
  chunkResult: Omit<ChunkProcessedResult, "sequence">;
} => {
  const result = processStreamChunk(chunk);
  let nextContent = content;
  let nextRawProviderContent = rawProviderContent;
  let nextRawProviderReasoning = rawProviderReasoning;
  let nextReasoning = reasoningText;

  if (result.control_frame) {
    callbacks.onControlFrame?.(result.control_frame);
  }
  updateModelLoadingState(result, callbacks);

  if (result.content) {
    nextRawProviderContent += result.content;
    nextContent = normalizeProviderContent(nextRawProviderContent, continuationPrefix, initialContent);
    nextReasoning = nextRawProviderReasoning;
    callbacks.onContentUpdate(assistantMessageId, nextContent);
  }
  if (result.reasoningContent !== null && result.reasoningContent !== undefined) {
    nextRawProviderReasoning += result.reasoningContent;
    nextContent = normalizeProviderContent(nextRawProviderContent, continuationPrefix, initialContent);
    nextReasoning = nextRawProviderReasoning;
  }
  if (nextReasoning !== reasoningText) {
    callbacks.onReasoningUpdate(assistantMessageId, nextReasoning);
  }
  // Merge generation fields from metadata chunks
  if (result.generation_request !== undefined) {
    accumulatedData.generation_request = {
      ...accumulatedData.generation_request,
      ...result.generation_request,
    };
  }
  if (result.generation_result !== undefined) {
    accumulatedData.generation_result = {
      ...accumulatedData.generation_result,
      ...result.generation_result,
    };
  }
  if (result.generation_telemetry !== undefined) {
    accumulatedData.generation_telemetry = {
      ...accumulatedData.generation_telemetry,
      ...result.generation_telemetry,
    };
  }
  if (result.persisted_chat_message !== undefined) {
    accumulatedData.persisted_chat_message = result.persisted_chat_message;
  }
  if (result.persisted_message !== undefined) {
    accumulatedData.persisted_message = result.persisted_message;
  }
  if (result.persistence_evidence !== undefined) {
    accumulatedData.persistence_evidence = result.persistence_evidence;
  }
  if (result.evidence_by_step !== undefined) {
    accumulatedData.evidence_by_step = result.evidence_by_step;
  }
  if (result.session_revision !== undefined) {
    accumulatedData.session_revision = result.session_revision;
  }

  return {
    content: nextContent,
    rawProviderContent: nextRawProviderContent,
    rawProviderReasoning: nextRawProviderReasoning,
    reasoningText: nextReasoning,
    chunkResult: {
      contentDelta: result.content,
      reasoningDelta: result.reasoningContent ?? null,
      accumulatedContent: nextContent,
      accumulatedReasoning: nextReasoning,
      finishReason: accumulatedData.generation_result?.finish_reason ?? null,
    },
  };
};

const updateTelemetryDraft = (
  draft: StreamTelemetryDraft,
  prevContent: string,
  prevReasoning: string,
  nextContent: string,
  nextReasoning: string,
): void => {
  const now = new Date().toISOString();
  const hasNewReasoning = nextReasoning.length > 0 && prevReasoning.length === 0;
  const hasNewContent = nextContent.length > 0 && prevContent.length === 0;

  if (hasNewReasoning) {
    if (draft.reasoningPartId === null) {
      // Lazily assign reasoning part ID on first delta
      draft.reasoningPartId = parsePartId(uuidv4());
    }
    draft.partTelemetry.set(draft.reasoningPartId, {
      source: "provider",
      generated_started_at: now,
      generated_completed_at: null,
    });
  }

  if (hasNewContent) {
    draft.partTelemetry.set(draft.answerPartId, {
      source: "provider",
      generated_started_at: now,
      generated_completed_at: null,
    });

    if (draft.reasoningPartId !== null) {
      // Record reasoning completion and transition at same timestamp
      const reasoningTelemetry = draft.partTelemetry.get(draft.reasoningPartId);
      if (reasoningTelemetry) {
        draft.partTelemetry.set(draft.reasoningPartId, {
          ...reasoningTelemetry,
          generated_completed_at: now,
        });
      }
      draft.transitionTelemetry.push({
        from_part_id: draft.reasoningPartId,
        to_part_id: draft.answerPartId,
        kind: "reasoning_to_answer",
        at: now,
      });
    }
  }
};

const dispatchChunkProcessed = async (
  onChunkProcessed: (result: ChunkProcessedResult) => Promise<void>,
  chunkResult: Omit<ChunkProcessedResult, "sequence">,
  sequence: number,
  partialContent: string,
  partialReasoning: string,
  hasGeneratedContent: boolean,
  telemetryDraft: StreamTelemetryDraft,
): Promise<void> => {
  try {
    await onChunkProcessed({ ...chunkResult, sequence });
  } catch (error) {
    throw new StreamLoopExecutionError("stream chunk workflow failed", {
      partialContent,
      partialReasoning,
      hasGeneratedContent,
      telemetryDraft,
      cause: error,
    });
  }
};

export const processChunkIteration = async (
  chunkValue: unknown,
  callbacks: StreamingCallbacks,
  assistantMessageId: MessageId,
  accumulatedData: StreamingGenerationData,
  content: string,
  initialContent: string,
  rawProviderContent: string,
  rawProviderReasoning: string,
  continuationPrefix: string | null,
  reasoningText: string,
  extractErrorMessage: (error: unknown, message: string) => unknown,
  telemetryDraft: StreamTelemetryDraft,
  sequence: number,
  onChunkProcessed: ((result: ChunkProcessedResult) => Promise<void>) | undefined,
): Promise<{
  content: string;
  rawProviderContent: string;
  rawProviderReasoning: string;
  reasoningText: string;
} | null> => {
  const prevContent = content;
  const prevReasoning = reasoningText;
  let processed: ReturnType<typeof applyProcessedChunk>;
  try {
    processed = applyProcessedChunk(
      chunkValue,
      callbacks,
      assistantMessageId,
      accumulatedData,
      content,
      initialContent,
      rawProviderContent,
      rawProviderReasoning,
      continuationPrefix,
      reasoningText,
    );
  } catch (error) {
    extractErrorMessage(error, "Error parsing response chunk");
    return null;
  }
  const prevReasoningPartId = telemetryDraft.reasoningPartId;
  updateTelemetryDraft(telemetryDraft, prevContent, prevReasoning, processed.content, processed.reasoningText);
  if (telemetryDraft.reasoningPartId !== null && prevReasoningPartId === null) {
    callbacks.onReasoningPartIdAssigned(assistantMessageId, telemetryDraft.reasoningPartId);
  }
  if (onChunkProcessed) {
    await dispatchChunkProcessed(
      onChunkProcessed,
      processed.chunkResult,
      sequence,
      processed.content,
      processed.reasoningText,
      rawProviderContent.length > 0 ||
        rawProviderReasoning.length > 0 ||
        (processed.chunkResult.contentDelta?.length ?? 0) > 0 ||
        (processed.chunkResult.reasoningDelta?.length ?? 0) > 0,
      telemetryDraft,
    );
  }
  return {
    content: processed.content,
    rawProviderContent: processed.rawProviderContent,
    rawProviderReasoning: processed.rawProviderReasoning,
    reasoningText: processed.reasoningText,
  };
};

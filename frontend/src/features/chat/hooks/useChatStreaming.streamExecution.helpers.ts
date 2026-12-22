import { v4 as uuidv4 } from "uuid";
import { buildStreamChunkReceivedTriggerEvent } from "@/features/chat/automation/events";
import type { StreamAutomationRuntime } from "@/features/chat/automation/streamRuntime";
import { isStructuredResponseFormat } from "@/features/chat/parameters/structuredOutput/structuredOutput";
import {
  assistantStreamPersistedMutationStepKind,
  createStreamMetadataPersistenceEvidence,
  createStreamMetadataPersistenceEvidenceFromMutationEvidence,
  getStreamPersistenceEvidenceForStep,
} from "@/features/chat/persistence/evidence";
import { createStreamStructuredOutputProjector } from "@/features/chat/structuredOutput/streamProjection";
import type { PersistedMutationEvidenceByStep, PersistedMutationExecutionEvidence } from "@/types/api/contracts.gen";
import type { ChatPromptConfig, PartTelemetryOutput } from "@/types/api/types.gen";
import type { ChatParams } from "@/types/chat";
import {
  type MessageId,
  type PartId,
  parsePartId,
  type SessionRevision,
  type WireModelId,
} from "@/types/semantic-types.gen";
import type { PersistedStreamMessageMetadata } from "../streaming/chatStream.chunks";
import type { StreamingGenerationData, StreamOptions } from "./useChatStreaming";
import type { StreamAutomationFlags } from "./useChatStreaming.automation";
import {
  type ChunkProcessedResult,
  StreamLoopExecutionError,
  type StreamTelemetryDraft,
} from "./useChatStreaming.loop";

export const createChunkProcessedHandler = (
  runtimeRef: React.MutableRefObject<StreamAutomationRuntime | null>,
  flags: StreamAutomationFlags,
  base: {
    selectedModel: WireModelId | null;
    chatParams: ChatParams;
    chatPromptConfig: ChatPromptConfig | null;
    assistantMessageId: MessageId;
    regeneratingSourceMessageId?: MessageId | null;
    continuationSourceMessageId?: MessageId | null;
  },
): ((result: ChunkProcessedResult) => Promise<void>) | undefined => {
  if (!flags.hasStreamChunkWorkflows) {
    return undefined;
  }
  const projector = isStructuredResponseFormat(base.chatParams.response_format)
    ? createStreamStructuredOutputProjector()
    : null;
  return async (chunkResult) => {
    if (!runtimeRef.current) {
      return;
    }
    await runtimeRef.current.dispatch(
      buildStreamChunkReceivedTriggerEvent({
        ...base,
        sequence: chunkResult.sequence,
        contentDelta: chunkResult.contentDelta,
        reasoningDelta: chunkResult.reasoningDelta,
        accumulatedContent: chunkResult.accumulatedContent,
        accumulatedReasoning: chunkResult.accumulatedReasoning,
        finishReason: chunkResult.finishReason,
        structuredOutput: projector?.project(chunkResult.accumulatedContent) ?? null,
      }),
    );
  };
};

export const applyFinalTelemetry = (
  accumulatedData: StreamingGenerationData,
  finalTelemetry: StreamTelemetryDraft,
): void => {
  if (accumulatedData.persisted_message) {
    return;
  }
  const hasTelemetry = finalTelemetry.partTelemetry.size > 0 || finalTelemetry.transitionTelemetry.length > 0;
  if (!hasTelemetry) return;
  accumulatedData.generation_telemetry = {
    ...accumulatedData.generation_telemetry,
    part_telemetry:
      finalTelemetry.partTelemetry.size > 0 ? partTelemetryMapToRecord(finalTelemetry.partTelemetry) : undefined,
    transition_telemetry:
      finalTelemetry.transitionTelemetry.length > 0 ? finalTelemetry.transitionTelemetry : undefined,
  };
};

const partTelemetryMapToRecord = (
  partTelemetry: ReadonlyMap<PartId, PartTelemetryOutput>,
): Record<string, PartTelemetryOutput> => Object.fromEntries(partTelemetry);

export const createTelemetryDraft = (): StreamTelemetryDraft => ({
  answerPartId: parsePartId(uuidv4()),
  reasoningPartId: null,
  partTelemetry: new Map(),
  transitionTelemetry: [],
});

export const finalizeTelemetryDraft = (
  draft: StreamTelemetryDraft,
  finalContent: string,
  finalReasoning: string,
  completedAt: string,
): StreamTelemetryDraft => {
  const result = {
    ...draft,
    partTelemetry: new Map(draft.partTelemetry),
    transitionTelemetry: [...draft.transitionTelemetry],
  };

  if (finalReasoning.length > 0 && draft.reasoningPartId) {
    const existing = result.partTelemetry.get(draft.reasoningPartId);
    if (existing && existing.generated_completed_at === null) {
      result.partTelemetry.set(draft.reasoningPartId, { ...existing, generated_completed_at: completedAt });
    }
  }

  if (finalContent.length > 0) {
    const existing = result.partTelemetry.get(draft.answerPartId);
    if (existing) {
      result.partTelemetry.set(draft.answerPartId, { ...existing, generated_completed_at: completedAt });
    }
  } else {
    // No answer content — drop answer part telemetry
    result.partTelemetry.delete(draft.answerPartId);
  }

  return result;
};

export const resolveStreamFailurePayload = (
  error: unknown,
  initialContent: string | undefined,
): {
  partialContent: string;
  partialReasoning: string;
  streamError: unknown;
  streamErrorMessage: string;
  hasNewContent: boolean;
} => {
  if (error instanceof StreamLoopExecutionError) {
    return {
      partialContent: error.partialContent,
      partialReasoning: error.partialReasoning,
      streamError: error.cause,
      streamErrorMessage: error.cause instanceof Error ? error.cause.message : String(error.cause),
      hasNewContent: error.hasGeneratedContent,
    };
  }

  return {
    partialContent: initialContent ?? "",
    partialReasoning: "",
    streamError: error,
    streamErrorMessage: error instanceof Error ? error.message : String(error),
    hasNewContent: false,
  };
};

export const buildAbortTelemetry = (
  error: unknown,
  telemetryDraft: StreamTelemetryDraft,
  partialContent: string,
  partialReasoning: string,
): StreamTelemetryDraft => {
  const partialAt = new Date().toISOString();
  const draft = error instanceof StreamLoopExecutionError ? error.telemetryDraft : telemetryDraft;
  return finalizeTelemetryDraft(draft, partialContent, partialReasoning, partialAt);
};

export const applyAbortTelemetry = (
  accumulatedData: StreamingGenerationData,
  abortTelemetry: StreamTelemetryDraft,
): void => {
  const hasTelemetry = abortTelemetry.partTelemetry.size > 0 || abortTelemetry.transitionTelemetry.length > 0;
  if (!hasTelemetry) return;
  accumulatedData.generation_telemetry = {
    ...accumulatedData.generation_telemetry,
    part_telemetry:
      abortTelemetry.partTelemetry.size > 0 ? partTelemetryMapToRecord(abortTelemetry.partTelemetry) : undefined,
    transition_telemetry:
      abortTelemetry.transitionTelemetry.length > 0 ? abortTelemetry.transitionTelemetry : undefined,
  };
};

export const buildMessageParts = (
  content: string,
  reasoningText: string,
  answerPartId: PartId,
  reasoningPartId: PartId | null,
): Array<Record<string, unknown>> => {
  const parts: Array<Record<string, unknown>> = [];
  if (reasoningText) {
    parts.push({ type: "reasoning", thinking: reasoningText, id: reasoningPartId ?? parsePartId(uuidv4()) });
  }
  if (content) {
    parts.push({ type: "text", text: content, id: answerPartId });
  } else if (!reasoningText) {
    parts.push({ type: "text", text: content, id: answerPartId });
  }
  return parts;
};

export const buildAbortParts = (
  abortTelemetry: StreamTelemetryDraft,
  partialContent: string,
  partialReasoning: string,
): Array<Record<string, unknown>> =>
  buildMessageParts(partialContent, partialReasoning, abortTelemetry.answerPartId, abortTelemetry.reasoningPartId);

export const createFinalStreamPersistenceEvidence = ({
  options,
  sessionRevision,
  persistedMessage,
  persistenceEvidence,
  evidenceByStep,
}: {
  options: StreamOptions;
  sessionRevision?: SessionRevision | null;
  persistedMessage?: PersistedStreamMessageMetadata | null;
  persistenceEvidence?: PersistedMutationExecutionEvidence | null;
  evidenceByStep?: PersistedMutationEvidenceByStep | null;
}) =>
  (() => {
    const mutationEvidence = getStreamPersistenceEvidenceForStep(
      evidenceByStep,
      persistenceEvidence,
      assistantStreamPersistedMutationStepKind({ isContinuation: Boolean(options.continuationSourceMessageId) }),
    );
    if (mutationEvidence) {
      return createStreamMetadataPersistenceEvidenceFromMutationEvidence(mutationEvidence);
    }
    return options.sessionId && sessionRevision && persistedMessage?.id
      ? createStreamMetadataPersistenceEvidence({
          sessionId: options.sessionId,
          revision: sessionRevision,
          step: assistantStreamPersistedMutationStepKind({
            isContinuation: Boolean(options.continuationSourceMessageId),
          }),
          messageId: persistedMessage.id,
          deletedSourceMessageId: options.deleteSourceAfterContinue
            ? (persistedMessage.deleted_source_message_id ?? null)
            : undefined,
        })
      : undefined;
  })();

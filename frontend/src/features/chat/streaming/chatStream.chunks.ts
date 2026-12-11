import type {
  DurableActionKind,
  PersistedMutationEvidenceByStep,
  PersistedMutationExecutionEvidence,
} from "@/types/api/contracts.gen";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import type {
  GenerationRequestSnapshot,
  GenerationResult,
  GenerationTelemetryOutput,
  ModelLoadingStreamEvent,
} from "@/types/api/types.gen";
import {
  type ActionId,
  type MessageId,
  parseActionId,
  parseMessageId,
  parseRequestCorrelationId,
  type RequestCorrelationId,
  type SessionRevision,
} from "@/types/semantic-types.gen";
import {
  type PersistedChatMessageStreamPayload,
  type PersistedStreamMessageMetadata,
  parseStreamingMetadataResponse,
} from "./chatStream.metadata";

export type {
  PersistedChatMessageStreamPayload,
  PersistedStreamMessageMetadata,
  StreamingMetadataResponse,
} from "./chatStream.metadata";

export interface StreamControlFrame {
  action_id: ActionId;
  request_correlation_id: RequestCorrelationId;
  assistant_message_id: MessageId;
  action_kind: DurableActionKind;
}

export interface StreamChunk {
  choices?: Array<{
    delta?: {
      content?: string;
      reasoning_content?: string;
    };
    finish_reason?: string | null;
  }>;
  model?: string;
  usage?: {
    prompt_tokens?: number;
    completion_tokens?: number;
    total_tokens?: number;
  };
}

type FrameParseResult<Value> = { kind: "no-match" } | { kind: "valid"; value: Value } | { kind: "invalid" };

type ProcessedMetadataChunk = {
  content: string | null;
  generation_request?: GenerationRequestSnapshot | null;
  generation_result?: GenerationResult | null;
  generation_telemetry?: GenerationTelemetryOutput | null;
  persisted_chat_message?: PersistedChatMessageStreamPayload | null;
  persisted_message?: PersistedStreamMessageMetadata | null;
  session_revision?: SessionRevision | null;
  persistence_evidence?: PersistedMutationExecutionEvidence | null;
  evidence_by_step?: PersistedMutationEvidenceByStep | null;
};

const CONTROL_FRAME_FIELDS = ["action_id", "request_correlation_id", "assistant_message_id", "action_kind"] as const;
const noMatch = (): FrameParseResult<never> => ({ kind: "no-match" });
const invalid = (): FrameParseResult<never> => ({ kind: "invalid" });

const processMetadataChunk = (chunk: unknown): FrameParseResult<ProcessedMetadataChunk> => {
  if (!isRecord(chunk) || chunk.type !== "metadata") return noMatch();
  const metadataChunk = parseStreamingMetadataResponse(chunk);
  if (metadataChunk === null) return invalid();
  return {
    kind: "valid",
    value: {
      content: null,
      generation_request: metadataChunk.generation_request,
      generation_result: metadataChunk.generation_result,
      generation_telemetry: metadataChunk.generation_telemetry,
      persisted_chat_message: metadataChunk.persisted_chat_message,
      persisted_message: metadataChunk.persisted_message,
      session_revision: metadataChunk.session_revision,
      persistence_evidence: metadataChunk.persistence_evidence,
      evidence_by_step: metadataChunk.evidence_by_step,
    },
  };
};

const processModelLoadingChunk = (chunk: unknown): FrameParseResult<ModelLoadingStreamEvent> => {
  if (!isRecord(chunk) || chunk.type !== "model_loading") return noMatch();
  const queuePosition = chunk.queue_position;
  if (typeof chunk.message !== "string") {
    return invalid();
  }
  if (queuePosition !== null && queuePosition !== undefined && typeof queuePosition !== "number") {
    return invalid();
  }
  if (typeof queuePosition === "number" && (!Number.isInteger(queuePosition) || queuePosition < 0)) {
    return invalid();
  }
  return {
    kind: "valid",
    value: {
      type: "model_loading",
      message: chunk.message,
      queue_position: queuePosition,
    },
  };
};

const processControlChunk = (chunk: unknown): FrameParseResult<StreamControlFrame> => {
  if (!isRecord(chunk) || !CONTROL_FRAME_FIELDS.some((field) => field in chunk)) return noMatch();
  if (
    typeof chunk.action_id !== "string" ||
    typeof chunk.request_correlation_id !== "string" ||
    typeof chunk.assistant_message_id !== "string"
  )
    return invalid();
  if (!isDurableActionKind(chunk.action_kind)) return invalid();
  try {
    return {
      kind: "valid",
      value: {
        action_id: parseActionId(chunk.action_id),
        request_correlation_id: parseRequestCorrelationId(chunk.request_correlation_id),
        assistant_message_id: parseMessageId(chunk.assistant_message_id),
        action_kind: chunk.action_kind,
      },
    };
  } catch {
    return invalid();
  }
};

const processOpenAIChunk = (chunk: unknown): { content: string | null; reasoningContent?: string | null } | null => {
  if (!isRecord(chunk) || !Array.isArray(chunk.choices)) {
    return null;
  }

  const first = chunk.choices[0];
  const delta = isRecord(first) && isRecord(first.delta) ? first.delta : {};
  const content = typeof delta.content === "string" ? delta.content : null;
  const reasoningContent = typeof delta.reasoning_content === "string" ? delta.reasoning_content : null;

  return {
    content,
    reasoningContent,
  };
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);
const isDurableActionKind = (value: unknown): value is DurableActionKind =>
  typeof value === "string" && Object.values(DURABLE_ACTION_KIND).some((kind) => kind === value);

export const processStreamChunk = (
  chunk: unknown,
): {
  content: string | null;
  reasoningContent?: string | null;
  modelLoading?: ModelLoadingStreamEvent;
  generation_request?: GenerationRequestSnapshot | null;
  generation_result?: GenerationResult | null;
  generation_telemetry?: GenerationTelemetryOutput | null;
  persisted_chat_message?: PersistedChatMessageStreamPayload | null;
  persisted_message?: PersistedStreamMessageMetadata | null;
  session_revision?: SessionRevision | null;
  persistence_evidence?: PersistedMutationExecutionEvidence | null;
  evidence_by_step?: PersistedMutationEvidenceByStep | null;
  control_frame?: StreamControlFrame;
} => {
  const controlFrame = processControlChunk(chunk);
  if (controlFrame.kind === "valid")
    return { content: null, reasoningContent: null, control_frame: controlFrame.value };
  if (controlFrame.kind === "invalid") return { content: null, reasoningContent: null };
  const modelLoadingResult = processModelLoadingChunk(chunk);
  if (modelLoadingResult.kind === "valid")
    return { content: null, reasoningContent: null, modelLoading: modelLoadingResult.value };
  if (modelLoadingResult.kind === "invalid") return { content: null, reasoningContent: null };
  const metadataResult = processMetadataChunk(chunk);
  if (metadataResult.kind === "valid") return { ...metadataResult.value, reasoningContent: null };
  if (metadataResult.kind === "invalid") return { content: null, reasoningContent: null };

  const openAIResult = processOpenAIChunk(chunk);
  if (openAIResult) return openAIResult;

  return { content: null, reasoningContent: null };
};

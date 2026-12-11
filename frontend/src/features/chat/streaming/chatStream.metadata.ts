import * as z from "zod";
import type { PersistedMutationEvidenceByStep, PersistedMutationExecutionEvidence } from "@/types/api/contracts.gen";
import type {
  ChatMessageResponse,
  DocumentPart,
  GenerationRequestSnapshot,
  GenerationResult,
  GenerationTelemetryOutput,
  ImagePart,
  InputAudioPart,
  OutputAudioPart,
  ReasoningPart,
  TextAttachmentPart,
  TextPart,
  UnknownPart,
} from "@/types/api/types.gen";
import {
  zChatMessageResponse,
  zDocumentPart,
  zGenerationRequestSnapshot,
  zGenerationResult,
  zGenerationTelemetryOutput,
  zImagePart,
  zInputAudioPart,
  zOutputAudioPart,
  zReasoningPart,
  zTextAttachmentPart,
  zTextPart,
  zUnknownPart,
} from "@/types/api/zod.gen";
import { type MessageId, parseMessageId, parseSessionRevision, type SessionRevision } from "@/types/semantic-types.gen";
import {
  hasOnlyAllowedFields,
  isRecord,
  parseEvidenceByStep,
  parsePersistedMutationEvidence,
} from "./chatStream.persistedMutationEvidence";

export interface PersistedStreamMessageMetadata {
  id: MessageId;
  parent_chat_message_id?: MessageId | null;
  continuation_source_message_id?: MessageId | null;
  deleted_source_message_id?: MessageId | null;
}

type PersistedChatMessageStreamPart =
  | TextPart
  | TextAttachmentPart
  | ImagePart
  | InputAudioPart
  | OutputAudioPart
  | DocumentPart
  | ReasoningPart
  | UnknownPart;

export type PersistedChatMessageStreamPayload = Omit<ChatMessageResponse, "parts"> & {
  parts: PersistedChatMessageStreamPart[];
};

const zPersistedChatMessageStreamPayload = zChatMessageResponse.extend({
  parts: z.array(
    z.union([
      zTextPart,
      zTextAttachmentPart,
      zImagePart,
      zInputAudioPart,
      zOutputAudioPart,
      zDocumentPart,
      zReasoningPart,
      zUnknownPart,
    ]),
  ),
});

export interface StreamingMetadataResponse {
  type: "metadata";
  generation_request?: GenerationRequestSnapshot | null;
  generation_result?: GenerationResult | null;
  generation_telemetry?: GenerationTelemetryOutput | null;
  persisted_chat_message?: PersistedChatMessageStreamPayload | null;
  persisted_message?: PersistedStreamMessageMetadata | null;
  session_revision?: SessionRevision | null;
  persistence_evidence?: PersistedMutationExecutionEvidence | null;
  evidence_by_step?: PersistedMutationEvidenceByStep | null;
}

const INVALID_FIELD = Symbol("invalid stream metadata field");
const STREAM_METADATA_FIELDS = new Set([
  "type",
  "generation_request",
  "generation_result",
  "generation_telemetry",
  "persisted_chat_message",
  "persisted_message",
  "session_revision",
  "persistence_evidence",
  "evidence_by_step",
]);
const PERSISTED_MESSAGE_FIELDS = new Set([
  "id",
  "parent_chat_message_id",
  "continuation_source_message_id",
  "deleted_source_message_id",
]);
type NullableMetadataField<T> = T | null | undefined | typeof INVALID_FIELD;

const parseNullableMetadataField = <Value>(
  record: Record<string, unknown>,
  field: string,
  parse: (value: unknown) => Value | null,
): NullableMetadataField<Value> => {
  if (!(field in record)) return undefined;
  if (record[field] === null) return null;
  return parse(record[field]) ?? INVALID_FIELD;
};

const parseWithSchema = <Value>(
  schema: { safeParse: (value: unknown) => { success: boolean; data?: Value } },
  value: unknown,
): Value | null => {
  const parsed = schema.safeParse(value);
  return parsed.success && parsed.data !== undefined ? parsed.data : null;
};

const isAsciiDigit = (char: string): boolean => char >= "0" && char <= "9";

const hasTrailingTimezoneOffset = (value: string): boolean => {
  if (value.length < 6) return false;
  const suffix = value.slice(-6);
  return (
    (suffix[0] === "+" || suffix[0] === "-") &&
    isAsciiDigit(suffix[1]) &&
    isAsciiDigit(suffix[2]) &&
    suffix[3] === ":" &&
    isAsciiDigit(suffix[4]) &&
    isAsciiDigit(suffix[5])
  );
};

const normalizeOffsetDateTime = (value: unknown): unknown => {
  if (typeof value !== "string" || !hasTrailingTimezoneOffset(value)) return value;
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? value : parsed.toISOString();
};

const parsePersistedChatMessageStreamPayload = (value: unknown): PersistedChatMessageStreamPayload | null => {
  const parsed = parseWithSchema<PersistedChatMessageStreamPayload>(zPersistedChatMessageStreamPayload, value);
  if (parsed !== null || !isRecord(value) || !("created_at" in value)) return parsed;
  return parseWithSchema<PersistedChatMessageStreamPayload>(zPersistedChatMessageStreamPayload, {
    ...value,
    created_at: normalizeOffsetDateTime(value.created_at),
  });
};

const parsePersistedMessageMetadata = (value: unknown): PersistedStreamMessageMetadata | null => {
  if (!isRecord(value) || !hasOnlyAllowedFields(value, PERSISTED_MESSAGE_FIELDS) || typeof value.id !== "string")
    return null;
  try {
    const parsed: PersistedStreamMessageMetadata = { id: parseMessageId(value.id) };
    for (const field of [
      "parent_chat_message_id",
      "continuation_source_message_id",
      "deleted_source_message_id",
    ] as const) {
      if (!(field in value)) continue;
      const candidate = value[field];
      if (candidate === null) {
        parsed[field] = null;
        continue;
      }
      if (typeof candidate !== "string") return null;
      parsed[field] = parseMessageId(candidate);
    }
    return parsed;
  } catch {
    return null;
  }
};

export const parseStreamingMetadataResponse = (value: unknown): StreamingMetadataResponse | null => {
  if (
    !isRecord(value) ||
    value.type !== "metadata" ||
    Object.keys(value).some((field) => !STREAM_METADATA_FIELDS.has(field))
  )
    return null;

  const generationRequest = parseNullableMetadataField(value, "generation_request", (candidate) =>
    parseWithSchema<GenerationRequestSnapshot>(zGenerationRequestSnapshot, candidate),
  );
  const generationResult = parseNullableMetadataField(value, "generation_result", (candidate) =>
    parseWithSchema<GenerationResult>(zGenerationResult, candidate),
  );
  const generationTelemetry = parseNullableMetadataField(value, "generation_telemetry", (candidate) =>
    parseWithSchema<GenerationTelemetryOutput>(zGenerationTelemetryOutput, candidate),
  );
  const persistedChatMessage = parseNullableMetadataField(value, "persisted_chat_message", (candidate) =>
    parsePersistedChatMessageStreamPayload(candidate),
  );
  const persistedMessage = parseNullableMetadataField(value, "persisted_message", parsePersistedMessageMetadata);
  const sessionRevision = parseNullableMetadataField(value, "session_revision", (candidate) => {
    if (typeof candidate !== "number") return null;
    try {
      return parseSessionRevision(candidate);
    } catch {
      return null;
    }
  });
  const persistenceEvidence = parseNullableMetadataField(value, "persistence_evidence", parsePersistedMutationEvidence);
  const evidenceByStep = parseNullableMetadataField(value, "evidence_by_step", parseEvidenceByStep);
  if (
    generationRequest === INVALID_FIELD ||
    generationResult === INVALID_FIELD ||
    generationTelemetry === INVALID_FIELD ||
    persistedChatMessage === INVALID_FIELD ||
    persistedMessage === INVALID_FIELD ||
    sessionRevision === INVALID_FIELD ||
    persistenceEvidence === INVALID_FIELD ||
    evidenceByStep === INVALID_FIELD
  )
    return null;

  return {
    type: "metadata",
    ...(generationRequest === undefined ? {} : { generation_request: generationRequest }),
    ...(generationResult === undefined ? {} : { generation_result: generationResult }),
    ...(generationTelemetry === undefined ? {} : { generation_telemetry: generationTelemetry }),
    ...(persistedChatMessage === undefined ? {} : { persisted_chat_message: persistedChatMessage }),
    ...(persistedMessage === undefined ? {} : { persisted_message: persistedMessage }),
    ...(sessionRevision === undefined ? {} : { session_revision: sessionRevision }),
    ...(persistenceEvidence === undefined ? {} : { persistence_evidence: persistenceEvidence }),
    ...(evidenceByStep === undefined ? {} : { evidence_by_step: evidenceByStep }),
  };
};

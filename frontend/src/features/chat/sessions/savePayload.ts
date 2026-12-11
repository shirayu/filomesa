import type {
  CreateChatSessionRequest,
  DecisionInputPart,
  DecisionOutputPart,
  DocumentPart,
  ExportTemporaryChatMessage,
  ExportTemporaryChatRequest,
  GenerationTelemetryInput,
  ImagePart,
  InputAudioPart,
  OutputAudioPart,
  ReasoningPart,
  SaveChatMessageRequest,
  SaveImagePartRequest,
  SaveInputAudioPartRequest,
  TextAttachmentPart,
  TextPart,
  UpdateChatSessionMessagesRequest,
} from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageId, SessionRevision } from "@/types/semantic-types.gen";

export type CreateChatSessionSaveRequest = CreateChatSessionRequest;
export type UpdateChatSessionSaveRequest = UpdateChatSessionMessagesRequest;

type MessagePart = Message["parts"][number];
type SaveMessagePart = SaveChatMessageRequest["parts"][number];
type TemporaryExportPart = ExportTemporaryChatMessage["parts"][number];
type SaveableMessage = Omit<Message, "id"> & { id: MessageId | null };
const getPartId = (part: MessagePart): string | null => {
  if (!("id" in part) || part.id === undefined || part.id === null) {
    return null;
  }
  return String(part.id);
};

const hasPartId = (partIds: ReadonlySet<string>, value: string | null | undefined): boolean =>
  value === null || value === undefined || partIds.has(value);

const logDroppedTelemetryRefs = (messageId: string | null | undefined, droppedRefs: number) => {
  if (droppedRefs === 0) {
    return;
  }

  console.debug("Dropped invalid generation telemetry references before saving chat message.", {
    messageId: messageId ?? null,
    droppedRefs,
  });
};

const isImagePart = (part: MessagePart): part is ImagePart =>
  part.type === "image" && typeof part.media_type === "string" && typeof part.media_asset_id === "string";
const isInputAudioPart = (part: MessagePart): part is InputAudioPart =>
  part.type === "input_audio" && typeof part.media_type === "string" && typeof part.media_asset_id === "string";
const isOutputAudioPart = (part: MessagePart): part is OutputAudioPart => part.type === "output_audio";
const isDocumentPart = (part: MessagePart): part is DocumentPart => part.type === "document";
const isSaveableTextPart = (part: MessagePart): part is TextPart | TextAttachmentPart | ReasoningPart =>
  part.type === "text" || part.type === "text_attachment" || part.type === "reasoning";
const isDecisionPart = (part: MessagePart): part is DecisionInputPart | DecisionOutputPart =>
  part.type === "decision_input" || part.type === "decision_output";

// Image/input-audio parts are asset references. Response metadata (filename, original size, URLs) is dropped here
// so it can never be sent back: the server derives it from the asset.
const toImageReference = (part: ImagePart): SaveImagePartRequest => {
  const { id, type, media_type, media_asset_id, quality_hint } = part;
  return {
    ...(id === undefined ? {} : { id }),
    type,
    media_type,
    media_asset_id,
    ...(quality_hint === undefined ? {} : { quality_hint }),
  };
};

const toInputAudioReference = (part: InputAudioPart): SaveInputAudioPartRequest => {
  const { id, type, media_type, media_asset_id, format } = part;
  return { ...(id === undefined ? {} : { id }), type, media_type, media_asset_id, format };
};

const toOutputAudioPart = (part: OutputAudioPart): OutputAudioPart => {
  const { id, type, media_asset_id, media_type, transcript } = part;
  return {
    ...(id === undefined ? {} : { id }),
    type,
    media_asset_id,
    media_type,
    transcript,
  };
};

const toDocumentPart = (part: DocumentPart): DocumentPart => {
  const { id, type, media_asset_id, media_type, title } = part;
  return {
    ...(id === undefined ? {} : { id }),
    type,
    media_asset_id,
    media_type,
    title,
  };
};

const toSaveMessagePart = (part: MessagePart): SaveMessagePart => {
  if (isImagePart(part)) {
    return toImageReference(part);
  }
  if (isInputAudioPart(part)) {
    return toInputAudioReference(part);
  }
  if (isOutputAudioPart(part)) {
    return toOutputAudioPart(part);
  }
  if (isSaveableTextPart(part) || isDecisionPart(part)) {
    return part;
  }
  throw new Error(`Cannot save a message part of type "${part.type}"`);
};

// Temporary exports keep every part type (including documents and unknown future parts) untouched.
const toTemporaryExportPart = (part: MessagePart): TemporaryExportPart => {
  if (isImagePart(part)) {
    return toImageReference(part);
  }
  if (isInputAudioPart(part)) {
    return toInputAudioReference(part);
  }
  if (isOutputAudioPart(part)) {
    return toOutputAudioPart(part);
  }
  if (isDocumentPart(part)) {
    return toDocumentPart(part);
  }
  return part;
};

export const toSaveMessageParts = (parts: readonly MessagePart[]): SaveMessagePart[] => parts.map(toSaveMessagePart);

const normalizeGenerationTelemetry = (
  telemetry: Message["generation_telemetry"] | undefined | null,
  parts: Message["parts"],
  messageId: SaveableMessage["id"],
): GenerationTelemetryInput | null => {
  if (!telemetry) {
    return null;
  }

  const partIds = new Set(parts.map(getPartId).filter((id): id is string => id !== null));
  const originalPartTelemetryCount = Object.keys(telemetry.part_telemetry ?? {}).length;
  const originalTransitionTelemetryCount = telemetry.transition_telemetry?.length ?? 0;
  const partTelemetry =
    telemetry.part_telemetry && partIds.size > 0
      ? Object.fromEntries(Object.entries(telemetry.part_telemetry).filter(([partId]) => partIds.has(partId)))
      : undefined;
  const transitionTelemetry = telemetry.transition_telemetry?.filter(
    (transition) => hasPartId(partIds, transition.from_part_id) && hasPartId(partIds, transition.to_part_id),
  );
  const keptPartTelemetryCount = Object.keys(partTelemetry ?? {}).length;
  const keptTransitionTelemetryCount = transitionTelemetry?.length ?? 0;
  logDroppedTelemetryRefs(
    messageId,
    originalPartTelemetryCount -
      keptPartTelemetryCount +
      (originalTransitionTelemetryCount - keptTransitionTelemetryCount),
  );

  return {
    started_at: telemetry.started_at ?? null,
    completed_at: telemetry.completed_at ?? null,
    time_to_first_token_ms: telemetry.time_to_first_token_ms ?? null,
    part_telemetry: partTelemetry && Object.keys(partTelemetry).length > 0 ? partTelemetry : null,
    transition_telemetry: transitionTelemetry && transitionTelemetry.length > 0 ? transitionTelemetry : null,
  };
};

const toSaveChatMessageRequest = (msg: SaveableMessage): SaveChatMessageRequest => ({
  id: msg.id ?? null,
  parent_chat_message_id: msg.parent_chat_message_id ?? null,
  created_at: msg.created_at ?? new Date().toISOString(),
  role: msg.role,
  parts: toSaveMessageParts(msg.parts),
  generation_request: msg.generation_request ?? null,
  generation_result: msg.generation_result ?? null,
  generation_telemetry: normalizeGenerationTelemetry(msg.generation_telemetry, msg.parts, msg.id),
  continuation_source_message_id: msg.continuation_source_message_id ?? null,
  edited_source_message_id: msg.edited_source_message_id ?? null,
});

export const buildCreateChatSessionRequest = (
  messages: SaveableMessage[],
  sessionTitle?: string | null,
): CreateChatSessionSaveRequest => ({
  session_title: sessionTitle ?? null,
  messages: messages.map(toSaveChatMessageRequest),
});

export const buildExportTemporaryChatRequest = (
  messages: SaveableMessage[],
  sessionTitle?: string | null,
): ExportTemporaryChatRequest => ({
  session_title: sessionTitle ?? null,
  messages: messages.map((message): ExportTemporaryChatMessage => {
    if (!message.id) {
      throw new Error("Temporary export message is missing an ID");
    }

    return {
      id: message.id,
      parent_chat_message_id: message.parent_chat_message_id ?? null,
      created_at: message.created_at ?? new Date().toISOString(),
      role: message.role,
      parts: message.parts.map(toTemporaryExportPart),
      generation_request: message.generation_request ?? null,
      generation_result: message.generation_result ?? null,
      generation_telemetry: normalizeGenerationTelemetry(message.generation_telemetry, message.parts, message.id),
      continuation_source_message_id: message.continuation_source_message_id ?? null,
      edited_source_message_id: message.edited_source_message_id ?? null,
    };
  }),
});

export const buildUpdateChatSessionRequest = (
  messages: SaveableMessage[],
  expectedRevision: SessionRevision,
): UpdateChatSessionSaveRequest => ({
  expected_revision: expectedRevision,
  messages: messages.map(toSaveChatMessageRequest),
});

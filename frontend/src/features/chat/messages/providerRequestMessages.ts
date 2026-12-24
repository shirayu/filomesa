import { FINISH_REASON, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type {
  AssistantProviderRequestPatchMessage,
  ChatCompletionRequestMessage,
  ReasoningPart,
  TextAttachmentPart,
  TextPart,
  UserProviderRequestPatchMessage,
} from "@/types/api/types.gen";
import type { Message } from "@/types/chat";

export type ProviderRequestPatchMessage = UserProviderRequestPatchMessage | AssistantProviderRequestPatchMessage;
type SourcePart = Message["parts"][number];
type SessionlessWireContentPart = ChatCompletionRequestMessage["content"] extends string | Array<infer Part>
  ? Part
  : never;
type UserPatchPart = UserProviderRequestPatchMessage["parts"][number];
type AssistantPatchPart = AssistantProviderRequestPatchMessage["parts"][number];

export class ProviderRequestContentError extends Error {
  constructor(
    message: string,
    readonly unsupportedPartType: string | null = null,
  ) {
    super(message);
    this.name = "ProviderRequestContentError";
  }
}

const isTextPart = (part: SourcePart): part is TextPart => part.type === "text" && typeof part.text === "string";
const isTextAttachmentPart = (part: SourcePart): part is TextAttachmentPart =>
  part.type === "text_attachment" && typeof part.filename === "string" && typeof part.text === "string";
const isReasoningPart = (part: SourcePart): part is ReasoningPart =>
  part.type === "reasoning" && typeof part.thinking === "string";
const isImagePart = (part: SourcePart): part is Extract<SourcePart, { type: "image" }> =>
  part.type === "image" && typeof part.media_asset_id === "string" && typeof part.media_type === "string";
const isInputAudioPart = (part: SourcePart): part is Extract<SourcePart, { type: "input_audio" }> =>
  part.type === "input_audio" &&
  typeof part.media_asset_id === "string" &&
  typeof part.media_type === "string" &&
  typeof part.format === "string";

const toTextAttachmentPatchPart = (part: TextAttachmentPart): TextAttachmentPart => ({
  type: "text_attachment",
  ...(part.kind === undefined ? {} : { kind: part.kind }),
  filename: part.filename,
  text: part.text,
});

const isDecisionPart = (part: SourcePart): boolean => part.type === "decision_input" || part.type === "decision_output";

/**
 * Decision content is display and storage content, never implicit chat context: whole Decision messages
 * (including any attachments) are dropped, so no provider payload carries them.
 */
export const excludeDecisionMessages = (messages: readonly Message[]): Message[] =>
  messages.filter((message) => !(message.parts ?? []).some(isDecisionPart));

/**
 * A failed or aborted answer that holds nothing a provider could read as conversation. Mirrors the backend
 * `ChatMessage.is_interrupted_without_output`; reasoning counts as nothing because it is never replayed.
 */
const isInterruptedWithoutOutput = (message: Message): boolean => {
  const result = message.generation_result;
  if (message.role !== MESSAGE_ROLE.ASSISTANT || !result) return false;
  if (!result.failure && result.finish_reason !== FINISH_REASON.ABORTED) return false;
  return (message.parts ?? []).every(
    (part) => isReasoningPart(part) || (isTextPart(part) && part.text.trim().length === 0),
  );
};

export const excludeInterruptedWithoutOutput = (messages: readonly Message[]): Message[] =>
  messages.filter((message) => !isInterruptedWithoutOutput(message));

/** Messages that may enter provider context. Every collection caller applies this before mapping. */
export const selectProviderContextMessages = (messages: readonly Message[]): Message[] =>
  excludeInterruptedWithoutOutput(excludeDecisionMessages(messages));

const hasMeaningfulSessionlessContent = (parts: SessionlessWireContentPart[]): boolean =>
  parts.some((part) => (part.type === "text" ? part.text.trim().length > 0 : true));

const hasMeaningfulProviderPatchContent = (parts: (UserPatchPart | AssistantPatchPart)[]): boolean =>
  parts.some((part) => {
    if (part.type === "text" || part.type === "text_attachment") return part.text.trim().length > 0;
    if (part.type === "reasoning") return part.thinking.trim().length > 0;
    return false;
  });

/**
 * Sessionless `/api/chat/completions` mapper. Consumes the closed wire content-part
 * union generated directly from the backend schema, so a future backend
 * wire part is a frontend build/test break here instead of a silent text fallback.
 */
export const toSessionlessChatCompletionMessage = (message: Message): ChatCompletionRequestMessage => {
  const sourceParts = message.parts ?? [];
  if (sourceParts.length === 0) {
    throw new ProviderRequestContentError("Message has no parts to send to the provider");
  }

  const content: SessionlessWireContentPart[] = sourceParts.map((part) => {
    if (isTextPart(part)) {
      return { type: "text", text: part.text };
    }
    if (isTextAttachmentPart(part)) {
      return { type: "text", text: `${part.filename}:\n${part.text}` };
    }
    if (isImagePart(part)) {
      return { type: "image_url", image_url: { url: part.media_asset_id } };
    }
    if (isInputAudioPart(part)) {
      return { type: "input_audio", input_audio: { data: part.media_asset_id, format: part.format } };
    }
    throw new ProviderRequestContentError(
      `Unsupported content part type for chat completion request: ${part.type}`,
      part.type,
    );
  });

  if (!hasMeaningfulSessionlessContent(content)) {
    throw new ProviderRequestContentError("Message content must include non-empty text, an image, or audio");
  }

  if (content.length === 1 && content[0].type === "text") {
    return { role: message.role, content: content[0].text };
  }

  return { role: message.role, content };
};

/**
 * Provider-only workflow patch mapper. Only text, text attachment, and (assistant-only)
 * reasoning parts are accepted for `ProviderRequestPatchMessage`; image/audio history is
 * never serialized through this path.
 */
export const toProviderRequestPatchMessage = (message: Message): ProviderRequestPatchMessage => {
  const sourceParts = message.parts ?? [];
  if (sourceParts.length === 0) {
    throw new ProviderRequestContentError("Message has no parts to send to the provider");
  }

  if (message.role === MESSAGE_ROLE.USER) {
    const parts: UserPatchPart[] = sourceParts.map((part) => {
      if (isTextPart(part)) return { type: "text", text: part.text };
      if (isTextAttachmentPart(part)) return toTextAttachmentPatchPart(part);
      throw new ProviderRequestContentError(
        `Unsupported content part type for user provider request patch message: ${part.type}`,
        part.type,
      );
    });
    if (!hasMeaningfulProviderPatchContent(parts)) {
      throw new ProviderRequestContentError(
        "Message content must include non-empty text, attachment text, or reasoning",
      );
    }
    return { role: message.role, parts };
  }

  if (message.role === MESSAGE_ROLE.ASSISTANT) {
    const parts: AssistantPatchPart[] = sourceParts.map((part) => {
      if (isTextPart(part)) return { type: "text", text: part.text };
      if (isTextAttachmentPart(part)) return toTextAttachmentPatchPart(part);
      if (isReasoningPart(part)) return { type: "reasoning", thinking: part.thinking };
      throw new ProviderRequestContentError(
        `Unsupported content part type for assistant provider request patch message: ${part.type}`,
        part.type,
      );
    });
    if (!hasMeaningfulProviderPatchContent(parts)) {
      throw new ProviderRequestContentError(
        "Message content must include non-empty text, attachment text, or reasoning",
      );
    }
    return { role: message.role, parts };
  }

  throw new ProviderRequestContentError(`Unsupported role for provider request patch message: ${message.role}`);
};

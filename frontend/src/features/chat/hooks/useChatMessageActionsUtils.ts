import { extractDisplayText, makeMessageKey } from "@/features/chat/messages/components/messageItemUtils";
import {
  type EditAttachmentOrderEntry,
  type EditOrderedAttachment,
  sourceEditAttachmentKey,
} from "@/features/chat/messages/editing";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatMessageResponse, ChatPromptConfig, TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import { createTemporaryMessageId } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

type OrderedEditableAttachment = RenderableImagePart | RenderableInputAudioPart | TextAttachmentPart;

const attachmentIdentity = (part: OrderedEditableAttachment): string => sourceEditAttachmentKey(part);

const preserveSourceAttachmentOrder = (
  source: Message,
  candidates: OrderedEditableAttachment[],
  additionalOrder: readonly EditAttachmentOrderEntry[] = [],
  resolvedOrder?: readonly EditOrderedAttachment[],
): OrderedEditableAttachment[] => {
  if (resolvedOrder) {
    if (resolvedOrder.length !== candidates.length) throw new Error("EDIT_ATTACHMENT_ORDER_UNPLACED_PART");
    return resolvedOrder.map(({ part }) => part);
  }
  const candidatesByIdentity = new Map(candidates.map((part) => [attachmentIdentity(part), part]));
  if (additionalOrder.length === 0) {
    return source.parts
      .filter(
        (part): part is OrderedEditableAttachment =>
          part.type === "image" || part.type === "input_audio" || part.type === "text_attachment",
      )
      .map((part) => candidatesByIdentity.get(attachmentIdentity(part)))
      .filter((part): part is OrderedEditableAttachment => part !== undefined);
  }
  throw new Error("EDIT_ATTACHMENT_ORDER_UNRESOLVED");
};

export const buildEditedSiblingMessage = (
  message: Message,
  newContent: string,
  imageParts: RenderableImagePart[],
  textAttachmentParts: TextAttachmentPart[] = [],
  audioParts: RenderableInputAudioPart[] = [],
  attachmentOrder: readonly EditAttachmentOrderEntry[] = [],
  resolvedOrder?: readonly EditOrderedAttachment[],
): Message => {
  const textPart = { type: "text" as const, text: newContent };
  const attachmentParts = preserveSourceAttachmentOrder(
    message,
    [...imageParts, ...audioParts, ...textAttachmentParts],
    attachmentOrder,
    resolvedOrder,
  );
  return {
    id: createTemporaryMessageId(),
    role: message.role,
    session_id: null,
    user_id: null,
    parent_chat_message_id: message.parent_chat_message_id ?? null,
    parts: [textPart, ...attachmentParts],
    edited_source_message_id: message.id ?? null,
    created_at: new Date().toISOString(),
    generation_request: undefined,
    generation_result: undefined,
    generation_telemetry: undefined,
  };
};

export const buildResentUserMessage = (targetMessage: Message): Message => {
  const attachmentParts =
    targetMessage.parts?.filter(
      (part): part is OrderedEditableAttachment =>
        part.type === "image" || part.type === "input_audio" || part.type === "text_attachment",
    ) ?? [];
  const textPart = { type: "text" as const, text: extractDisplayText(targetMessage) };
  return {
    id: createTemporaryMessageId(),
    role: targetMessage.role,
    session_id: null,
    user_id: null,
    parent_chat_message_id: targetMessage.parent_chat_message_id ?? null,
    parts: [textPart, ...attachmentParts],
    created_at: new Date().toISOString(),
    generation_request: undefined,
    generation_result: undefined,
    generation_telemetry: undefined,
  };
};

export const buildContinuedAssistantMessage = (sourceMessage: Message, sourceContent: string): Message => ({
  id: sourceMessage.id ?? null,
  role: MESSAGE_ROLE.ASSISTANT,
  session_id: null,
  user_id: null,
  parent_chat_message_id: sourceMessage.parent_chat_message_id ?? null,
  parts: [{ type: "text", text: sourceContent }],
  created_at: sourceMessage.created_at ?? null,
  generation_request: undefined,
  generation_result: undefined,
  generation_telemetry: undefined,
});

export const findUniqueSavedCanonicalMessage = (
  targetMessage: Message,
  savedMessages: ChatMessageResponse[],
): ChatMessageResponse | null => {
  const targetKey = makeMessageKey(targetMessage);
  const candidates = savedMessages.filter((savedMessage) => makeMessageKey(savedMessage) === targetKey);
  if (candidates.length !== 1) return null;
  return candidates[0] ?? null;
};

export const applySavedCanonicalMessage = (
  siblingMessage: Message,
  savedMessages: ChatMessageResponse[] | undefined,
  applyCanonicalMessage: (optimisticId: MessageId, message: ChatMessageResponse) => void,
): Message | null => {
  if (!savedMessages) return siblingMessage;

  const savedSibling = findUniqueSavedCanonicalMessage(siblingMessage, savedMessages);
  if (!savedSibling?.id || !siblingMessage.id) return siblingMessage;

  applyCanonicalMessage(siblingMessage.id, savedSibling);
  return savedSibling;
};

export const buildContinuationRequest = (
  sourceMessage: Message,
  sourceContent: string,
  branchToParent: Message[],
  buildRequestMessages: (
    historyMessages: Message[],
    currentMessage: Message,
    promptConfig: ChatPromptConfig | null | undefined,
  ) => Message[],
  promptConfig: ChatPromptConfig | null | undefined,
): Message[] => {
  const historyMessages = branchToParent.slice(0, -1);
  const parentMessage = branchToParent[branchToParent.length - 1];
  const baseRequestMessages = buildRequestMessages(historyMessages, parentMessage, promptConfig);

  return [...baseRequestMessages, buildContinuedAssistantMessage(sourceMessage, sourceContent)];
};

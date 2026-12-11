import { decisionCopyText } from "@/features/chat/decision/decisionMessagePolicy";
import { getChatRoleStyle } from "@/features/chat/shared/roles";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

export const getRoleStyle = (role: Message["role"]): string => {
  if (role === MESSAGE_ROLE.USER) return getChatRoleStyle(MESSAGE_ROLE.USER).message;
  if (role === MESSAGE_ROLE.SYSTEM) return getChatRoleStyle(MESSAGE_ROLE.SYSTEM).message;
  return "";
};

export const getRoleMessageMargin = (role: Message["role"]): string => {
  if (role === MESSAGE_ROLE.USER) return getChatRoleStyle(MESSAGE_ROLE.USER).messageMargin;
  if (role === MESSAGE_ROLE.SYSTEM) return getChatRoleStyle(MESSAGE_ROLE.SYSTEM).messageMargin;
  return "";
};

export const getRoleHeaderStyle = (role: Message["role"]): string => getChatRoleStyle(role).header;

export const isWithinInteractiveElement = (element: HTMLElement | null): boolean => {
  if (!element) {
    return false;
  }
  return Boolean(element.closest("button, a, textarea, input, select, summary, details, [data-prevent-edit]"));
};

export const hasTextSelectionWithin = (container: HTMLElement): boolean => {
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || selection.toString().trim().length === 0) {
    return false;
  }

  const { anchorNode, focusNode } = selection;
  if (!anchorNode || !focusNode) {
    return false;
  }

  return container.contains(anchorNode) || container.contains(focusNode);
};

export const extractReasoningText = (message: Message): string => {
  if (message.role !== MESSAGE_ROLE.ASSISTANT) {
    return "";
  }
  return message.parts
    .filter((part) => part.type === "reasoning")
    .map((part) => ("thinking" in part && typeof part.thinking === "string" ? part.thinking : ""))
    .join("\n\n")
    .trim();
};

// The backend's `text_content` is a search-index value derived from parts (incl. text attachments)
// and must not be rendered as the message body. Build the display text from `parts` directly instead.
export const extractDisplayText = (message: Pick<Message, "parts">): string =>
  message.parts
    .filter((part) => part.type === "text")
    .map((part) => ("text" in part && typeof part.text === "string" ? part.text : ""))
    .join(" ");

/** Copy action text: display text, or the deterministic summary for a Decision card that has none. */
export const extractCopyText = (message: Message): string => decisionCopyText(message) ?? extractDisplayText(message);

const normalizeMessageTimestamp = (value: string | null | undefined): string => {
  if (!value) return "";
  const timestamp = Date.parse(value);
  return Number.isNaN(timestamp) ? value : new Date(timestamp).toISOString();
};

export const makeMessageKey = (
  message: Pick<Message, "role" | "parent_chat_message_id" | "created_at" | "parts">,
  parentOverride?: MessageId | null,
) => {
  const parentId = parentOverride === undefined ? message.parent_chat_message_id : parentOverride;
  return `${message.role}::${parentId ?? "root"}::${normalizeMessageTimestamp(message.created_at)}::${extractDisplayText(message)}`;
};

export const normalizeId = (value: MessageId | null | undefined): MessageId | null => {
  if (!value) {
    return null;
  }
  return value.trim().length > 0 ? value : null;
};

export const getCanEnterEditMode = ({
  canEditMessage,
  isProjectedAssistantEditContinuation,
  isEditing,
  hasEditingMessage,
  isLoading,
  isStreaming,
  isStreamingCurrentMessage,
  hasMessageId,
  isSavingEdit,
}: {
  canEditMessage: boolean;
  isProjectedAssistantEditContinuation?: boolean;
  isEditing: boolean;
  hasEditingMessage: boolean;
  isLoading: boolean;
  isStreaming: boolean | undefined;
  isStreamingCurrentMessage: boolean;
  hasMessageId: boolean;
  isSavingEdit: boolean;
}): boolean => {
  return (
    canEditMessage &&
    !isProjectedAssistantEditContinuation &&
    !isEditing &&
    !hasEditingMessage &&
    !isLoading &&
    !isStreaming &&
    !isStreamingCurrentMessage &&
    hasMessageId &&
    !isSavingEdit
  );
};

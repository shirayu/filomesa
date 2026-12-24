import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { excludeInterruptedWithoutOutput } from "@/features/chat/messages/providerRequestMessages";
import { HISTORY_MESSAGE_SELECTION, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatPromptConfig, ChatPromptTemplate, GenerationContextSelection } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { createTemporaryMessageId } from "@/types/chat";

export const resolveContextSelection = (
  branchMessages: Message[],
  config?: ChatPromptConfig | null,
): { historyMessages: Message[]; contextSelection: GenerationContextSelection } => {
  // Dropped before selection, so an empty interrupted answer neither uses a history slot nor completes a pair.
  const existingMessages = excludeInterruptedWithoutOutput(branchMessages);
  const count = config?.history_message_count;
  const historyMessages =
    config?.history_message_selection === HISTORY_MESSAGE_SELECTION.COMPLETED_USER_ASSISTANT_PAIRS
      ? selectCompletedUserAssistantPairs(existingMessages)
      : count == null
        ? existingMessages
        : count === 0
          ? []
          : existingMessages.slice(-count);
  const message_ids = historyMessages.flatMap((message) =>
    message.session_id !== null && message.id !== null ? [message.id] : [],
  );
  return {
    historyMessages,
    contextSelection: { message_ids, selected_message_count: historyMessages.length },
  };
};

const selectCompletedUserAssistantPairs = (messages: Message[]): Message[] => {
  const selected: Message[] = [];
  for (let index = 0; index + 1 < messages.length; ) {
    const userMessage = messages[index];
    const assistantMessage = messages[index + 1];
    if (userMessage?.role === MESSAGE_ROLE.USER && assistantMessage?.role === MESSAGE_ROLE.ASSISTANT) {
      selected.push(userMessage, assistantMessage);
      index += 2;
    } else {
      index += 1;
    }
  }
  return selected;
};

export const buildRequestMessages = (
  existingMessages: Message[],
  userMessage: Message,
  config?: ChatPromptConfig | null,
): Message[] => {
  const { historyMessages: trimmedHistory } = resolveContextSelection(existingMessages, config);
  const baseMessages = [...trimmedHistory, userMessage];

  const template = config?.manual_prompt_template;
  if (!template) return baseMessages;

  const wrappedMessages = baseMessages.map((message) => wrapMessageWithTemplate(message, template));
  const hasSystemMessage = wrappedMessages.some((message) => message.role === MESSAGE_ROLE.SYSTEM);
  if (template.before_system && !hasSystemMessage) {
    const after = template.after_system ?? "";
    wrappedMessages.unshift({
      id: createTemporaryMessageId(),
      role: MESSAGE_ROLE.SYSTEM,
      parts: [{ type: "text", text: `${template.before_system}${after}` }],
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: new Date().toISOString(),
      isStreaming: false,
    });
  }

  if (template.before_assistant) {
    wrappedMessages.push({
      id: createTemporaryMessageId(),
      role: MESSAGE_ROLE.ASSISTANT,
      parts: [{ type: "text", text: template.before_assistant }],
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: new Date().toISOString(),
      isStreaming: false,
    });
  }

  return wrappedMessages;
};

const wrapMessageWithTemplate = (message: Message, template: ChatPromptTemplate): Message => {
  const currentContent = extractDisplayText(message);
  const nextContent = wrapContentForRole(message.role, currentContent, template);
  if (nextContent === currentContent) return message;

  // lint: domain-spread-allow - same-context prompt template wrapping preserves message identity
  return {
    ...message,
    parts: message.parts.map((part) => (part.type === "text" ? { ...part, text: nextContent } : part)),
  };
};

const wrapContentForRole = (role: Message["role"], content: string, template: ChatPromptTemplate): string => {
  const wrappers: Record<string, { before?: string; after?: string }> = {
    system: { before: template.before_system, after: template.after_system },
    user: { before: template.before_user, after: template.after_user },
  };
  const { before = "", after = "" } = wrappers[role] ?? {};
  if (!before && !after) return content;
  return `${before}${content}${after}`;
};

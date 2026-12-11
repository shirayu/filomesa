import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";

let messageIndex = 0;

export const resetMessageIndex = () => {
  messageIndex = 0;
};

export const createMessage = (overrides: Partial<Message> & { text_content?: string } = {}): Message => {
  const textContent = overrides.text_content ?? "";
  return {
    id: overrides.id ?? buildMessageId(`msg-${messageIndex++}`),
    role: overrides.role ?? "user",
    parts: overrides.parts ?? [{ type: "text", text: textContent }],
    text_content: textContent,
    session_id: null,
    user_id: null,
    parent_chat_message_id: overrides.parent_chat_message_id ?? null,
    created_at: overrides.created_at ?? new Date().toISOString(),
    generation_request: null,
    generation_result: null,
    generation_telemetry: null,
    isStreaming: false,
    ...overrides,
  };
};

export const buildTree = (...messages: Message[]): ChatTree => {
  const nodeMap = new Map<NonNullable<Message["id"]>, ChatTreeNode>();
  const nodes: ChatTreeNode[] = messages.map((message) => {
    const node: ChatTreeNode = { message, children: [] };
    if (message.id) {
      nodeMap.set(message.id, node);
    }
    return node;
  });

  const roots: ChatTreeNode[] = [];
  for (const node of nodes) {
    const parentChatMessageId = node.message.parent_chat_message_id;
    if (!parentChatMessageId) {
      roots.push(node);
      continue;
    }
    const parentNode = nodeMap.get(parentChatMessageId);
    if (!parentNode) {
      roots.push(node);
      continue;
    }
    parentNode.children.push(node);
  }

  return { roots, nodeMap };
};

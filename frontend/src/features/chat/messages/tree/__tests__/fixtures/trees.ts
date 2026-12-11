import { createTestMessage } from "@/features/chat/test-utils";
import type { ChatTree, Message } from "@/types/chat";
import { buildChatTreeFromMessages } from "../../builders";

/**
 * Create simple linear branch tree
 */
export const createSimpleBranchTree = (): ChatTree => {
  const messages: Message[] = [
    createTestMessage({
      id: "1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    }),
    createTestMessage({
      id: "2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      parent_chat_message_id: "1",
      created_at: "2024-01-01T00:00:01Z",
    }),
    createTestMessage({
      id: "3",
      role: "user",
      parts: [{ type: "text", text: "How are you?" }],
      parent_chat_message_id: "2",
      created_at: "2024-01-01T00:00:02Z",
    }),
  ];
  return buildChatTreeFromMessages(messages);
};

/**
 * Create tree with multiple branches
 */
export const createMultiBranchTree = (): ChatTree => {
  const messages: Message[] = [
    createTestMessage({
      id: "1",
      role: "user",
      parts: [{ type: "text", text: "Root" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    }),
    createTestMessage({
      id: "2a",
      role: "assistant",
      parts: [{ type: "text", text: "Branch A" }],
      parent_chat_message_id: "1",
      created_at: "2024-01-01T00:00:01Z",
    }),
    createTestMessage({
      id: "2b",
      role: "assistant",
      parts: [{ type: "text", text: "Branch B" }],
      parent_chat_message_id: "1",
      created_at: "2024-01-01T00:00:02Z",
    }),
    createTestMessage({
      id: "3a",
      role: "user",
      parts: [{ type: "text", text: "Continue A" }],
      parent_chat_message_id: "2a",
      created_at: "2024-01-01T00:00:03Z",
    }),
  ];
  return buildChatTreeFromMessages(messages);
};

/**
 * Create tree with multiple roots
 */
export const createMultiRootTree = (): ChatTree => {
  const messages: Message[] = [
    createTestMessage({
      id: "1",
      role: "user",
      parts: [{ type: "text", text: "Root 1" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    }),
    createTestMessage({
      id: "2",
      role: "user",
      parts: [{ type: "text", text: "Root 2" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:01Z",
    }),
    createTestMessage({
      id: "3",
      role: "assistant",
      parts: [{ type: "text", text: "Child of Root 1" }],
      parent_chat_message_id: "1",
      created_at: "2024-01-01T00:00:02Z",
    }),
  ];
  return buildChatTreeFromMessages(messages);
};

/**
 * Create deep tree for traversal testing
 */
export const createDeepTree = (): ChatTree => {
  const messages: Message[] = [
    createTestMessage({
      id: "1",
      role: "user",
      parts: [{ type: "text", text: "Level 1" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    }),
    createTestMessage({
      id: "2",
      role: "assistant",
      parts: [{ type: "text", text: "Level 2" }],
      parent_chat_message_id: "1",
      created_at: "2024-01-01T00:00:01Z",
    }),
    createTestMessage({
      id: "3",
      role: "user",
      parts: [{ type: "text", text: "Level 3" }],
      parent_chat_message_id: "2",
      created_at: "2024-01-01T00:00:02Z",
    }),
    createTestMessage({
      id: "4",
      role: "assistant",
      parts: [{ type: "text", text: "Level 4" }],
      parent_chat_message_id: "3",
      created_at: "2024-01-01T00:00:03Z",
    }),
    createTestMessage({
      id: "5",
      role: "user",
      parts: [{ type: "text", text: "Level 5" }],
      parent_chat_message_id: "4",
      created_at: "2024-01-01T00:00:04Z",
    }),
  ];
  return buildChatTreeFromMessages(messages);
};

/**
 * Create empty tree
 */
export const createEmptyTree = (): ChatTree => {
  return { roots: [], nodeMap: new Map() };
};

/**
 * Create single message tree
 */
export const createSingleMessageTree = (): ChatTree => {
  const messages: Message[] = [
    createTestMessage({
      id: "1",
      role: "user",
      parts: [{ type: "text", text: "Single message" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    }),
  ];
  return buildChatTreeFromMessages(messages);
};

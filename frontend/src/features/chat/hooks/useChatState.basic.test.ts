import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { testMessageId } from "@/features/chat/test-utils";
import { buildMessageId, buildPartId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { createAssistantMessage, createUserMessage } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { MessageId } from "@/types/semantic-types.gen";
import { trustedTokenCount } from "@/types/semantic-types.gen";
import { useChatState } from "./useChatState";

const assertId = (value: MessageId | null): MessageId => {
  if (!value) {
    throw new Error("Expected message id to be defined");
  }
  return value;
};

const createTestMessage = ({
  id,
  role = "user",
  parentChatMessageId = null,
  createdAt,
}: {
  id: string;
  role?: Message["role"];
  parentChatMessageId?: string | null;
  createdAt: string;
}): Message => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text: `${id}-content` }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: parentChatMessageId ? buildMessageId(parentChatMessageId) : null,
  created_at: createdAt,
  isStreaming: false,
});

describe("useChatState - basic functionality", () => {
  it("should initialize with correct default state", () => {
    const { result } = renderHook(() => useChatState());

    expect(result.current.messages).toEqual([]);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.error).toBe(null);
    expect(result.current.regeneratingMessageId).toBe(null);
  });

  describe("addMessage", () => {
    it("should add a message", () => {
      const { result } = renderHook(() => useChatState());
      const message = createUserMessage("Hello");
      const messageId = assertId(message.id);

      act(() => {
        result.current.addMessage(message);
      });

      expect(result.current.messages).toHaveLength(1);
      expect(result.current.messages[0]).toEqual(message);
      expect(result.current.activeMessageId).toBe(messageId);
      expect(result.current.chatTree.nodeMap.get(messageId)?.message).toEqual(message);
    });

    it("should add multiple messages in order", () => {
      const { result } = renderHook(() => useChatState());

      const message1 = createUserMessage("First");
      const message1Id = assertId(message1.id);
      const message2 = createUserMessage("Second", message1Id);
      const message2Id = assertId(message2.id);

      act(() => {
        result.current.addMessage(message1);
        result.current.addMessage(message2);
      });

      expect(result.current.messages).toHaveLength(2);
      expect(result.current.messages[0]).toEqual(message1);
      expect(result.current.messages[1]).toEqual(message2);
      expect(result.current.activeMessageId).toBe(message2Id);
      expect(result.current.chatTree.nodeMap.get(message2Id)?.message).toEqual(message2);
      expect(result.current.chatTree.nodeMap.get(message1Id)?.children).toHaveLength(1);
    });
  });

  describe("updateMessageContent", () => {
    it("should update message content by ID", () => {
      const { result } = renderHook(() => useChatState());
      const messageId = "assistant-123";
      const message = createAssistantMessage(buildMessageId(messageId));

      act(() => {
        result.current.addMessage(message);
      });

      act(() => {
        result.current.updateMessageContent(buildMessageId(messageId), "Updated content");
      });

      expect(extractDisplayText(result.current.messages[0])).toBe("Updated content");
    });

    it("should not change anything for non-existent ID", () => {
      const { result } = renderHook(() => useChatState());
      const message = createUserMessage("Original");
      const messageId = assertId(message.id);

      act(() => {
        result.current.addMessage(message);
      });

      act(() => {
        result.current.updateMessageContent(buildMessageId("non-existent-id"), "New content");
      });

      expect(extractDisplayText(result.current.messages[0])).toBe("Original");
      const node = result.current.chatTree.nodeMap.get(messageId);
      expect(node && extractDisplayText(node.message)).toBe("Original");
    });
  });

  describe("finishStreaming", () => {
    it("should finish streaming for the specified message ID", () => {
      const { result } = renderHook(() => useChatState());
      const messageId = "assistant-123";
      const message = createAssistantMessage(buildMessageId(messageId));

      act(() => {
        result.current.addMessage(message);
      });

      expect(result.current.messages[0].isStreaming).toBe(true);

      act(() => {
        result.current.finishStreaming(buildMessageId(messageId), {
          generation_request: { model: "gpt-4" },
          generation_result: {
            token_usage: { total_tokens: trustedTokenCount(100), prompt_tokens: null, completion_tokens: null },
          },
        });
      });

      expect(result.current.messages[0].isStreaming).toBe(false);
      expect(result.current.messages[0].generation_request?.model).toBe("gpt-4");
      expect(result.current.messages[0].generation_result?.token_usage?.total_tokens).toBe(100);
    });

    it("keeps terminal metadata from replacing the local tree before runtime-history settled apply", () => {
      const { result } = renderHook(() => useChatState());
      const user = createUserMessage("Question");
      user.id = buildMessageId("user-1");
      const sourceAssistant = createAssistantMessage(buildMessageId("source-assistant"), user.id);
      sourceAssistant.isStreaming = false;
      const temporaryAssistant = createAssistantMessage(buildMessageId("temp-assistant"), user.id);
      const persisted: ChatMessageResponse = {
        id: buildMessageId("persisted-assistant"),
        role: "assistant",
        parts: [{ id: buildPartId("persisted-part"), type: "text", text: "Persisted answer" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: user.id,
        continuation_source_message_id: buildMessageId("source-assistant"),
        created_at: "2024-01-01T00:00:00Z",
        generation_telemetry: {
          part_telemetry: {
            "persisted-part": { source: "answer" },
          },
        },
      };

      act(() => {
        result.current.addMessage(user);
        result.current.addMessage(sourceAssistant);
        result.current.addMessage(temporaryAssistant);
      });

      act(() => {
        result.current.finishStreaming(buildMessageId("temp-assistant"), {
          final_content: "local draft",
          persisted_chat_message: persisted,
          persisted_message: {
            id: buildMessageId("persisted-assistant"),
            parent_chat_message_id: user.id,
            continuation_source_message_id: buildMessageId("source-assistant"),
            deleted_source_message_id: null,
          },
        });
      });

      expect(result.current.chatTree.nodeMap.has(buildMessageId("persisted-assistant"))).toBe(false);
      const local = result.current.chatTree.nodeMap.get(buildMessageId("temp-assistant"))?.message;
      expect(local).toMatchObject({
        id: buildMessageId("temp-assistant"),
        parent_chat_message_id: buildMessageId("user-1"),
        isStreaming: false,
      });
      expect(result.current.activeMessageId).toBe(buildMessageId("temp-assistant"));
      expect(result.current.messages.map((message) => message.id)).toEqual([
        buildMessageId("user-1"),
        buildMessageId("temp-assistant"),
      ]);
      expect(result.current.messages.at(-1)).toMatchObject({
        id: buildMessageId("temp-assistant"),
        parent_chat_message_id: buildMessageId("user-1"),
        isStreaming: false,
      });
    });
  });

  describe("removeMessage", () => {
    it("should remove message by ID", () => {
      const { result } = renderHook(() => useChatState());

      const message1 = createUserMessage("First");
      const message1Id = assertId(message1.id);
      const message2 = createUserMessage("Second", message1Id);
      const message2Id = assertId(message2.id);

      act(() => {
        result.current.addMessage(message1);
        result.current.addMessage(message2);
      });

      act(() => {
        result.current.removeMessage(message2Id);
      });

      expect(result.current.messages).toHaveLength(1);
      expect(result.current.messages[0]).toEqual(message1);
      expect(result.current.activeMessageId).toBe(message1Id);
      expect(result.current.chatTree.nodeMap.has(message2Id)).toBe(false);
    });
  });

  describe("clearAllMessages", () => {
    it("should clear all messages", () => {
      const { result } = renderHook(() => useChatState());

      const message1 = createUserMessage("First");
      const message1Id = assertId(message1.id);
      const message2 = createUserMessage("Second", message1Id);
      const message2Id = assertId(message2.id);

      act(() => {
        result.current.addMessage(message1);
        result.current.addMessage(message2);
      });

      expect(result.current.chatTree.nodeMap.has(message1Id)).toBe(true);
      expect(result.current.chatTree.nodeMap.has(message2Id)).toBe(true);

      act(() => {
        result.current.clearAllMessages();
      });

      expect(result.current.messages).toEqual([]);
      expect(result.current.chatTree.roots).toEqual([]);
      expect(result.current.activeMessageId).toBe(null);
    });
  });

  describe("resetState", () => {
    it("should reset loading and error state", () => {
      const { result } = renderHook(() => useChatState());
      const error: OperationError = { source: "stream", message: "Test error", retryable: false };

      act(() => {
        result.current.setIsLoading(true);
        result.current.setStreamingMessageId(buildMessageId("test-id"));
        result.current.setError(error);
        result.current.setRegeneratingMessageId(buildMessageId("regen-target"));
      });

      act(() => {
        result.current.resetState();
      });

      expect(result.current.isLoading).toBe(false);
      expect(result.current.streamingMessageId).toBe(null);
      expect(result.current.error).toBe(null);
      expect(result.current.regeneratingMessageId).toBe(null);
    });
  });

  describe("state changes", () => {
    it("should change loading state with setIsLoading", () => {
      const { result } = renderHook(() => useChatState());

      act(() => {
        result.current.setIsLoading(true);
      });

      expect(result.current.isLoading).toBe(true);
    });

    it("should change streaming message ID with setStreamingMessageId", () => {
      const { result } = renderHook(() => useChatState());

      act(() => {
        result.current.setStreamingMessageId(buildMessageId("test-id"));
      });

      expect(result.current.streamingMessageId).toBe(buildMessageId("test-id"));
    });

    it("should change error state with setError", () => {
      const { result } = renderHook(() => useChatState());
      const error: OperationError = { source: "stream", message: "Test error", retryable: false };

      act(() => {
        result.current.setError(error);
      });

      expect(result.current.error).toBe(error);
    });

    it("should change regenerating message id with setRegeneratingMessageId", () => {
      const { result } = renderHook(() => useChatState());

      act(() => {
        result.current.setRegeneratingMessageId(buildMessageId("assistant-123"));
      });

      expect(result.current.regeneratingMessageId).toBe(buildMessageId("assistant-123"));
    });
  });

  describe("loadMessages", () => {
    it("should rebuild chat tree from linear messages", () => {
      const { result } = renderHook(() => useChatState());
      const root = createUserMessage("Root");
      const rootId = assertId(root.id);
      const child = createAssistantMessage(testMessageId("assistant-child"), rootId);
      const grandChild = createUserMessage("Grand Child", testMessageId("assistant-child"));
      const grandChildId = assertId(grandChild.id);

      act(() => {
        result.current.loadMessages([root, child, grandChild]);
      });

      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        rootId,
        testMessageId("assistant-child"),
        grandChildId,
      ]);
      expect(result.current.chatTree.nodeMap.get(rootId)?.children).toHaveLength(1);
      expect(result.current.activeMessageId).toBe(grandChildId);
    });

    it("should switch active branch when active message id changes", () => {
      const { result } = renderHook(() => useChatState());
      const root = createTestMessage({
        id: "root-node",
        createdAt: "2024-01-01T00:00:00Z",
      });
      const branchA = createTestMessage({
        id: "branch-a",
        parentChatMessageId: "root-node",
        createdAt: "2024-01-02T00:00:00Z",
      });
      const branchB = createTestMessage({
        id: "branch-b",
        role: "assistant",
        parentChatMessageId: "root-node",
        createdAt: "2024-01-03T00:00:00Z",
      });
      const branchBLeaf = createTestMessage({
        id: "branch-b-leaf",
        parentChatMessageId: "branch-b",
        createdAt: "2024-01-04T00:00:00Z",
      });

      act(() => {
        result.current.loadMessages([root, branchA, branchB, branchBLeaf]);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("branch-b-leaf"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("root-node"),
        buildMessageId("branch-b"),
        buildMessageId("branch-b-leaf"),
      ]);

      act(() => {
        result.current.setActiveMessageId(buildMessageId("branch-a"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("branch-a"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("root-node"),
        buildMessageId("branch-a"),
      ]);
    });

    it("should update message id and reparent descendants", () => {
      const { result } = renderHook(() => useChatState());
      const root = createTestMessage({
        id: "root-node",
        createdAt: "2024-01-01T00:00:00Z",
      });
      const child = createTestMessage({
        id: buildMessageId("temp-child"),
        parentChatMessageId: "root-node",
        createdAt: "2024-01-02T00:00:00Z",
      });
      const grandChild = createTestMessage({
        id: buildMessageId("grand-child"),
        parentChatMessageId: buildMessageId("temp-child"),
        createdAt: "2024-01-03T00:00:00Z",
      });

      act(() => {
        result.current.loadMessages([root, child, grandChild]);
      });

      act(() => {
        result.current.updateMessageId(buildMessageId("temp-child"), buildMessageId("persisted-child"));
      });

      expect(result.current.chatTree.nodeMap.has(buildMessageId("temp-child"))).toBe(false);
      expect(result.current.chatTree.nodeMap.has(buildMessageId("persisted-child"))).toBe(true);
      expect(
        result.current.chatTree.nodeMap.get(buildMessageId("persisted-child"))?.message.parent_chat_message_id,
      ).toBe(buildMessageId("root-node"));
      expect(result.current.chatTree.nodeMap.get(buildMessageId("grand-child"))?.message.parent_chat_message_id).toBe(
        buildMessageId("persisted-child"),
      );
    });
  });

  describe("applyCanonicalMessage", () => {
    it("should apply canonical message and update activeMessageId if it was pointing to optimisticId", () => {
      const { result } = renderHook(() => useChatState());
      const message = createUserMessage("optimistic");
      message.id = buildMessageId("opt-id");

      act(() => {
        result.current.addMessage(message);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("opt-id"));

      const canonical: ChatMessageResponse = {
        id: buildMessageId("canonical-id"),
        role: "user",
        parts: [{ type: "text", text: "canonical text" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      };

      act(() => {
        result.current.applyCanonicalMessage(buildMessageId("opt-id"), canonical);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("canonical-id"));
    });

    it("should apply canonical message but NOT update activeMessageId if it was not pointing to optimisticId", () => {
      const { result } = renderHook(() => useChatState());
      const message1 = createUserMessage("optimistic");
      message1.id = buildMessageId("opt-id");
      const message2 = createUserMessage("other");
      message2.id = buildMessageId("other-id");

      act(() => {
        result.current.addMessage(message1);
        result.current.addMessage(message2);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("other-id"));

      const canonical: ChatMessageResponse = {
        id: buildMessageId("canonical-id"),
        role: "user",
        parts: [{ type: "text", text: "canonical text" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      };

      act(() => {
        result.current.applyCanonicalMessage(buildMessageId("opt-id"), canonical);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("other-id"));
    });
  });
});

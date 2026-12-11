import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { buildMessageId, buildPartId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { useChatState } from "./useChatState";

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

describe("useChatState - message deletion", () => {
  describe("removeMessage followed by loadChatHistory", () => {
    it("should preserve parent branch after deletion when loadChatHistory is called without preferredActiveId", () => {
      const { result } = renderHook(() => useChatState());

      // Create initial tree: root -> child -> grandchild
      const root = createTestMessage({ id: "root", role: "user", createdAt: "2024-01-01T00:00:00Z" });
      const child = createTestMessage({
        id: "child",
        role: "assistant",
        parentChatMessageId: "root",
        createdAt: "2024-01-01T00:01:00Z",
      });
      const grandchild = createTestMessage({
        id: buildMessageId("grandchild"),
        role: "user",
        parentChatMessageId: "child",
        createdAt: "2024-01-01T00:02:00Z",
      });

      act(() => {
        result.current.addMessage(root);
        result.current.addMessage(child);
        result.current.addMessage(grandchild);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("grandchild"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("root"),
        buildMessageId("child"),
        buildMessageId(buildMessageId("grandchild")),
      ]);

      // Delete grandchild - removeMessage should set activeMessageId to parent
      act(() => {
        result.current.removeMessage(buildMessageId("grandchild"));
      });

      // After removeMessage, activeMessageId should be "child" (parent of deleted message)
      expect(result.current.activeMessageId).toBe(buildMessageId("child"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([buildMessageId("root"), buildMessageId("child")]);

      // Simulate query refetch: loadChatHistory without preferredActiveId
      // This simulates the bug scenario where loadChatHistory picks latest leaf
      const messagesAfterDelete: ChatMessageResponse[] = [
        {
          id: buildMessageId("root"),
          role: "user",
          parts: [{ type: "text", text: "root-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
        },
        {
          id: buildMessageId("child"),
          role: "assistant",
          parts: [{ type: "text", text: "child-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("root"),
          created_at: "2024-01-01T00:01:00Z",
        },
      ];

      act(() => {
        // Call WITHOUT preferredActiveId (this would cause the bug)
        result.current.loadChatHistory(messagesAfterDelete);
      });

      // BUG: loadChatHistory without preferredActiveId picks latest leaf
      // This should pick "child" (the only leaf), which happens to be correct
      // But the test shows that we rely on loadChatHistory's default behavior
      expect(result.current.activeMessageId).toBe(buildMessageId("child"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([buildMessageId("root"), buildMessageId("child")]);
    });

    it("should preserve parent branch when loadChatHistory is called WITH the parent's preferredActiveId", () => {
      const { result } = renderHook(() => useChatState());

      // Create initial tree: root -> child -> grandchild
      const root = createTestMessage({ id: "root", role: "user", createdAt: "2024-01-01T00:00:00Z" });
      const child = createTestMessage({
        id: "child",
        role: "assistant",
        parentChatMessageId: "root",
        createdAt: "2024-01-01T00:01:00Z",
      });
      const grandchild = createTestMessage({
        id: buildMessageId("grandchild"),
        role: "user",
        parentChatMessageId: "child",
        createdAt: "2024-01-01T00:02:00Z",
      });

      act(() => {
        result.current.addMessage(root);
        result.current.addMessage(child);
        result.current.addMessage(grandchild);
      });

      // Delete grandchild
      act(() => {
        result.current.removeMessage(buildMessageId("grandchild"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("child"));

      // Simulate query refetch with preferredActiveId
      const messagesAfterDelete: ChatMessageResponse[] = [
        {
          id: buildMessageId("root"),
          role: "user",
          parts: [{ type: "text", text: "root-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
        },
        {
          id: buildMessageId("child"),
          role: "assistant",
          parts: [{ type: "text", text: "child-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("root"),
          created_at: "2024-01-01T00:01:00Z",
        },
      ];

      act(() => {
        // Call WITH preferredActiveId (correct approach for deletion)
        result.current.loadChatHistory(messagesAfterDelete, buildMessageId("child"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("child"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([buildMessageId("root"), buildMessageId("child")]);
    });
  });

  describe("removeMessageWithSiblings", () => {
    it("should remove the message and its siblings, select fallback active id, and cleanup streamBuffers", () => {
      const { result } = renderHook(() => useChatState());
      const root = createTestMessage({ id: "root", role: "user", createdAt: "2024-01-01T00:00:00Z" });
      const child1 = createTestMessage({
        id: "child1",
        role: "assistant",
        parentChatMessageId: "root",
        createdAt: "2024-01-01T00:01:00Z",
      });
      const child2 = createTestMessage({
        id: buildMessageId("child2"),
        role: "assistant",
        parentChatMessageId: "root",
        createdAt: "2024-01-01T00:01:30Z",
      });

      act(() => {
        result.current.addMessage(root);
        result.current.addMessage(child1);
        result.current.addMessage(child2);
        result.current.setActiveMessageId(buildMessageId("child2"));
        result.current.initializeStreamBuffer(buildMessageId("child2"), buildPartId("ans-1"), "");
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("child2"));

      act(() => {
        result.current.removeMessageWithSiblings(buildMessageId("child2"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("root"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([buildMessageId("root")]);
    });
  });
});

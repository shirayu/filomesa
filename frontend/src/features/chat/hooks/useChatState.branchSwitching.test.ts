import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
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

describe("useChatState - branch switching", () => {
  describe("Branch switching prevention - regression test", () => {
    it("should preserve current branch when new messages are added and loadChatHistory is called", () => {
      // Scenario: U1-A1-U2-A2, then resend U2 to create U2'-A3, then add U3 after A2
      // Expected: Stay on U3 branch, not switch to A3
      const { result } = renderHook(() => useChatState());

      // Create initial tree: U1 -> A1 -> U2 -> A2
      const u1 = createTestMessage({ id: "u1", role: "user", createdAt: "2024-01-01T00:00:00Z" });
      const a1 = createTestMessage({
        id: buildMessageId("a1"),
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:01Z",
      });
      const u2 = createTestMessage({
        id: buildMessageId("u2"),
        role: "user",
        parentChatMessageId: buildMessageId("a1"),
        createdAt: "2024-01-01T00:00:02Z",
      });
      const a2 = createTestMessage({
        id: buildMessageId("a2"),
        role: "assistant",
        parentChatMessageId: buildMessageId("u2"),
        createdAt: "2024-01-01T00:00:03Z",
      });

      act(() => {
        result.current.addMessage(u1);
        result.current.addMessage(a1);
        result.current.addMessage(u2);
        result.current.addMessage(a2);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("a2"));

      // Simulate resending U2 - creates sibling U2' with child A3
      // IMPORTANT: A3 timestamp is AFTER U3 to reproduce the bug
      const u2Prime = createTestMessage({
        id: "u2-prime",
        role: "user",
        parentChatMessageId: buildMessageId("a1"),
        createdAt: "2024-01-01T00:00:04Z",
      });
      const a3 = createTestMessage({
        id: "a3",
        role: "assistant",
        parentChatMessageId: "u2-prime",
        createdAt: "2024-01-01T00:00:10Z", // Later than u3!
      });

      act(() => {
        result.current.addMessage(u2Prime);
        result.current.addMessage(a3);
      });

      // After resend, we're now viewing a3
      expect(result.current.activeMessageId).toBe(buildMessageId("a3"));

      // Now switch back to a2 branch manually
      act(() => {
        result.current.setActiveMessageId(buildMessageId("a2"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("a2"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("u1"),
        buildMessageId(buildMessageId("a1")),
        buildMessageId(buildMessageId("u2")),
        buildMessageId(buildMessageId("a2")),
      ]);

      // Add new message U3 after A2
      const u3 = createTestMessage({
        id: "u3",
        role: "user",
        parentChatMessageId: buildMessageId("a2"),
        createdAt: "2024-01-01T00:00:06Z",
      });

      act(() => {
        result.current.addMessage(u3);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("u3"));

      // Simulate what happens when loadChatHistory is called after auto-save
      // Build API flat message array with all branches
      const messages: ChatMessageResponse[] = [
        {
          id: buildMessageId("u1"),
          role: "user",
          parts: [{ type: "text", text: "u1" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
        },
        {
          id: buildMessageId("a1"),
          role: "assistant",
          parts: [{ type: "text", text: buildMessageId("a1") }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("u1"),
          created_at: "2024-01-01T00:00:01Z",
        },
        {
          id: buildMessageId("u2"),
          role: "user",
          parts: [{ type: "text", text: buildMessageId("u2") }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("a1"),
          created_at: "2024-01-01T00:00:02Z",
        },
        {
          id: buildMessageId("a2"),
          role: "assistant",
          parts: [{ type: "text", text: buildMessageId("a2") }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("u2"),
          created_at: "2024-01-01T00:00:03Z",
        },
        {
          id: buildMessageId("u3"),
          role: "user",
          parts: [{ type: "text", text: "u3" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("a2"),
          created_at: "2024-01-01T00:00:06Z",
        },
        {
          id: buildMessageId("u2-prime"),
          role: "user",
          parts: [{ type: "text", text: "u2-prime" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("a1"),
          created_at: "2024-01-01T00:00:04Z",
        },
        {
          id: buildMessageId("a3"),
          role: "assistant",
          parts: [{ type: "text", text: "a3" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("u2-prime"),
          created_at: "2024-01-01T00:00:10Z", // Later than u3!
        },
      ];

      // Call loadChatHistory WITHOUT preferredActiveId (bug scenario)
      // This should NOT switch to a3 branch even though a3 is newer than u3
      act(() => {
        result.current.loadChatHistory(messages);
      });

      // The fix preserves the current active branch (u3) instead of
      // always picking the latest leaf globally
      expect(result.current.activeMessageId).toBe(buildMessageId("u3"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("u1"),
        buildMessageId(buildMessageId("a1")),
        buildMessageId(buildMessageId("u2")),
        buildMessageId(buildMessageId("a2")),
        buildMessageId("u3"),
      ]);
    });
  });

  describe("Additional branch switching scenarios", () => {
    it("should preserve active branch when switching between sibling branches manually", () => {
      const { result } = renderHook(() => useChatState());

      // Create tree with two sibling branches
      const u1 = createTestMessage({ id: "u1", role: "user", createdAt: "2024-01-01T00:00:00Z" });
      const a1 = createTestMessage({
        id: buildMessageId("a1"),
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:01Z",
      });
      const a2 = createTestMessage({
        id: buildMessageId("a2"),
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:02Z",
      });

      act(() => {
        result.current.addMessage(u1);
        result.current.addMessage(a1);
        result.current.addMessage(a2);
      });

      // Currently viewing a2
      expect(result.current.activeMessageId).toBe(buildMessageId("a2"));

      // Switch to a1 manually
      act(() => {
        result.current.setActiveMessageId(buildMessageId("a1"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("a1"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("u1"),
        buildMessageId(buildMessageId("a1")),
      ]);

      // Simulate loadChatHistory (e.g., after title generation)
      const messages: ChatMessageResponse[] = [
        {
          id: buildMessageId("u1"),
          role: "user",
          parts: [{ type: "text", text: "u1" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
        },
        {
          id: buildMessageId("a1"),
          role: "assistant",
          parts: [{ type: "text", text: buildMessageId("a1") }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("u1"),
          created_at: "2024-01-01T00:00:01Z",
        },
        {
          id: buildMessageId("a2"),
          role: "assistant",
          parts: [{ type: "text", text: buildMessageId("a2") }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("u1"),
          created_at: "2024-01-01T00:00:02Z",
        },
      ];

      act(() => {
        result.current.loadChatHistory(messages);
      });

      // Should stay on a1, not switch to a2 even though a2 is newer
      expect(result.current.activeMessageId).toBe(buildMessageId("a1"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("u1"),
        buildMessageId(buildMessageId("a1")),
      ]);
    });

    it("should preserve branch after delete when multiple siblings exist", () => {
      const { result } = renderHook(() => useChatState());

      // Create tree: u1 -> (a1, a2, a3)
      const u1 = createTestMessage({ id: "u1", role: "user", createdAt: "2024-01-01T00:00:00Z" });
      const a1 = createTestMessage({
        id: buildMessageId("a1"),
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:01Z",
      });
      const a2 = createTestMessage({
        id: buildMessageId("a2"),
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:02Z",
      });
      const a3 = createTestMessage({
        id: "a3",
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:03Z",
      });

      act(() => {
        result.current.addMessage(u1);
        result.current.addMessage(a1);
        result.current.addMessage(a2);
        result.current.addMessage(a3);
      });

      // Currently viewing a3
      expect(result.current.activeMessageId).toBe(buildMessageId("a3"));

      // Switch to a2
      act(() => {
        result.current.setActiveMessageId(buildMessageId("a2"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("a2"));

      // Delete a2
      act(() => {
        result.current.removeMessage(buildMessageId("a2"));
      });

      // Should fall back to latest sibling a3 (not parent)
      expect(result.current.activeMessageId).toBe(buildMessageId("a3"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([buildMessageId("u1"), buildMessageId("a3")]);
    });

    it("should handle consecutive message operations correctly", () => {
      const { result } = renderHook(() => useChatState());

      // Initial message
      const u1 = createTestMessage({ id: "u1", role: "user", createdAt: "2024-01-01T00:00:00Z" });

      act(() => {
        result.current.addMessage(u1);
      });

      // Add assistant response
      const a1 = createTestMessage({
        id: buildMessageId("a1"),
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:01Z",
      });

      act(() => {
        result.current.addMessage(a1);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("a1"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("u1"),
        buildMessageId(buildMessageId("a1")),
      ]);

      // Update message content
      act(() => {
        result.current.updateMessageContent(buildMessageId("a1"), "updated content");
      });

      expect(extractDisplayText(result.current.messages[1])).toBe("updated content");

      // Add another message
      const u2 = createTestMessage({
        id: buildMessageId("u2"),
        role: "user",
        parentChatMessageId: buildMessageId("a1"),
        createdAt: "2024-01-01T00:00:02Z",
      });

      act(() => {
        result.current.addMessage(u2);
      });

      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("u1"),
        buildMessageId(buildMessageId("a1")),
        buildMessageId(buildMessageId("u2")),
      ]);
      expect(result.current.activeMessageId).toBe(buildMessageId("u2"));
    });

    it("should handle loadChatHistory after removeMessage correctly", () => {
      const { result } = renderHook(() => useChatState());

      // Initial tree
      const u1 = createTestMessage({ id: "u1", role: "user", createdAt: "2024-01-01T00:00:00Z" });
      const a1 = createTestMessage({
        id: buildMessageId("a1"),
        role: "assistant",
        parentChatMessageId: "u1",
        createdAt: "2024-01-01T00:00:01Z",
      });
      const u2 = createTestMessage({
        id: buildMessageId("u2"),
        role: "user",
        parentChatMessageId: buildMessageId("a1"),
        createdAt: "2024-01-01T00:00:02Z",
      });

      act(() => {
        result.current.addMessage(u1);
        result.current.addMessage(a1);
        result.current.addMessage(u2);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("u2"));

      // Remove u2
      act(() => {
        result.current.removeMessage(buildMessageId("u2"));
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("a1"));

      // Load from API (simulating query refresh after deletion)
      const messages: ChatMessageResponse[] = [
        {
          id: buildMessageId("u1"),
          role: "user",
          parts: [{ type: "text", text: "u1" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
        },
        {
          id: buildMessageId("a1"),
          role: "assistant",
          parts: [{ type: "text", text: buildMessageId("a1") }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("u1"),
          created_at: "2024-01-01T00:00:01Z",
        },
      ];

      act(() => {
        result.current.loadChatHistory(messages);
      });

      // Should preserve a1 as active (it's still a leaf)
      expect(result.current.activeMessageId).toBe(buildMessageId("a1"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("u1"),
        buildMessageId(buildMessageId("a1")),
      ]);
    });
  });
});

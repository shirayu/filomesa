import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import { useChatState } from "./useChatState";

describe("useChatState - message addition", () => {
  describe("New message addition scenario", () => {
    it("should switch to latest message branch when new messages are added and loadChatHistory is called", () => {
      const { result } = renderHook(() => useChatState());

      // Initial tree: root -> child1
      const messagesInitial: ChatMessageResponse[] = [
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
          id: buildMessageId("child1"),
          role: "assistant",
          parts: [{ type: "text", text: "child1-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("root"),
          created_at: "2024-01-01T00:01:00Z",
        },
      ];

      act(() => {
        result.current.loadChatHistory(messagesInitial);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("child1"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([buildMessageId("root"), buildMessageId("child1")]);

      // User sends new message -> assistant responds -> saved
      // Updated tree: root -> child1 -> grandchild
      const messagesAfterNewMessage: ChatMessageResponse[] = [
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
          id: buildMessageId("child1"),
          role: "assistant",
          parts: [{ type: "text", text: "child1-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("root"),
          created_at: "2024-01-01T00:01:00Z",
        },
        {
          id: buildMessageId("grandchild"),
          role: "assistant",
          parts: [{ type: "text", text: "grandchild-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("child1"),
          created_at: "2024-01-01T00:02:00Z",
        },
      ];

      // Simulate auto-save -> query invalidation -> loadChatHistory
      // This should switch to the new message (grandchild)
      act(() => {
        // Call WITHOUT preferredActiveId (normal behavior after new message)
        result.current.loadChatHistory(messagesAfterNewMessage);
      });

      // Should automatically switch to latest leaf (grandchild)
      expect(result.current.activeMessageId).toBe(buildMessageId("grandchild"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([
        buildMessageId("root"),
        buildMessageId("child1"),
        buildMessageId("grandchild"),
      ]);
    });

    it("should NOT switch to latest message if preferredActiveId is provided (regression scenario)", () => {
      const { result } = renderHook(() => useChatState());

      // Initial state
      const messagesInitial: ChatMessageResponse[] = [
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
          id: buildMessageId("child1"),
          role: "assistant",
          parts: [{ type: "text", text: "child1-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("root"),
          created_at: "2024-01-01T00:01:00Z",
        },
      ];

      act(() => {
        result.current.loadChatHistory(messagesInitial);
      });

      expect(result.current.activeMessageId).toBe(buildMessageId("child1"));

      // New message added
      const messagesAfterNewMessage: ChatMessageResponse[] = [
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
          id: buildMessageId("child1"),
          role: "assistant",
          parts: [{ type: "text", text: "child1-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("root"),
          created_at: "2024-01-01T00:01:00Z",
        },
        {
          id: buildMessageId("grandchild"),
          role: "assistant",
          parts: [{ type: "text", text: "grandchild-content" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: buildMessageId("child1"),
          created_at: "2024-01-01T00:02:00Z",
        },
      ];

      // BUG SCENARIO: If we pass preferredActiveId="child1" (old activeMessageId)
      // it will NOT switch to the new message "grandchild"
      act(() => {
        result.current.loadChatHistory(messagesAfterNewMessage, buildMessageId("child1"));
      });

      // This is the regression: stays at "child1" instead of moving to "grandchild"
      expect(result.current.activeMessageId).toBe(buildMessageId("child1"));
      expect(result.current.messages.map((msg) => msg.id)).toEqual([buildMessageId("root"), buildMessageId("child1")]);
    });
  });
});

import { describe, expect, it, vi } from "vitest";
import { buildChatTreeFromMessages, resolveActiveBranchMessages } from "@/features/chat/messages/tree";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { loadHistoryWithPreferredActiveId } from "../useChatPageEffects.helpers";

describe("loadHistoryWithPreferredActiveId - sibling deletion scenario", () => {
  it("should display sibling after deletion when preferred ID is set", () => {
    // Initial: user-1 -> assistant-1, assistant-2 (siblings)
    // After deleting assistant-2, preferred ID = assistant-1

    const messagesAfterDeletion: Message[] = [
      {
        id: buildMessageId("user-1"),
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("assistant-1"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 1" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:01Z",
      },
    ];

    let loadedActiveId: MessageId | null | undefined;
    const mockLoadChatHistory = vi.fn((_messages: Message[], activeId?: MessageId | null) => {
      loadedActiveId = activeId;
    });

    const pendingRef: { current: MessageId | null | undefined } = { current: buildMessageId("assistant-1") };
    const preservedRef: { current: MessageId | null | undefined } = { current: undefined };

    loadHistoryWithPreferredActiveId(messagesAfterDeletion, mockLoadChatHistory, pendingRef, preservedRef);

    // Should call loadChatHistory with assistant-1
    expect(mockLoadChatHistory).toHaveBeenCalledTimes(1);
    expect(mockLoadChatHistory).toHaveBeenCalledWith(messagesAfterDeletion, buildMessageId("assistant-1"));
    expect(loadedActiveId).toBe(buildMessageId("assistant-1"));
    expect(pendingRef.current).toBeUndefined();

    // Verify that assistant-1 would be correctly displayed
    const tree = buildChatTreeFromMessages(messagesAfterDeletion);
    const branchMessages = resolveActiveBranchMessages(tree, buildMessageId("assistant-1"));
    expect(branchMessages.map((m) => m.id)).toEqual([buildMessageId("user-1"), buildMessageId("assistant-1")]);
  });

  it("should show only parent if activeId was incorrectly set to parent", () => {
    // This demonstrates the BUG: if we set activeId to parent instead of sibling

    const messagesAfterDeletion: Message[] = [
      {
        id: buildMessageId("user-1"),
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("assistant-1"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 1" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:01Z",
      },
    ];

    const tree = buildChatTreeFromMessages(messagesAfterDeletion);

    // If activeId = user-1 (parent), only user-1 is shown
    const branchWithParent = resolveActiveBranchMessages(tree, buildMessageId("user-1"));
    expect(branchWithParent.map((m) => m.id)).toEqual([buildMessageId("user-1")]);
    // assistant-1 exists but is NOT displayed!

    // If activeId = assistant-1 (sibling), both are shown
    const branchWithSibling = resolveActiveBranchMessages(tree, buildMessageId("assistant-1"));
    expect(branchWithSibling.map((m) => m.id)).toEqual([buildMessageId("user-1"), buildMessageId("assistant-1")]);
  });
});

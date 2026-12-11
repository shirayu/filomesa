import { act, renderHook } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { useChatState } from "./useChatState";

const createTestMessage = ({
  id,
  role,
  parentChatMessageId = null,
  createdAt,
}: {
  id: string;
  role: Message["role"];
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

describe("useChatState - assistant edit continuation projection", () => {
  it("adds carried messages to display messages without changing active branch or saveable messages", () => {
    const { result } = renderHook(() => useChatState());
    const user1 = createTestMessage({ id: "user-1", role: "user", createdAt: "2024-01-01T00:00:00Z" });
    const assistant1 = createTestMessage({
      id: "assistant-1",
      role: "assistant",
      parentChatMessageId: "user-1",
      createdAt: "2024-01-01T00:00:01Z",
    });
    const user2 = createTestMessage({
      id: "user-2",
      role: "user",
      parentChatMessageId: "assistant-1",
      createdAt: "2024-01-01T00:00:02Z",
    });
    const assistant2 = createTestMessage({
      id: "assistant-2",
      role: "assistant",
      parentChatMessageId: "user-2",
      createdAt: "2024-01-01T00:00:03Z",
    });
    const editedAssistant = createTestMessage({
      id: "assistant-1-edited",
      role: "assistant",
      parentChatMessageId: "user-1",
      createdAt: "2024-01-01T00:00:04Z",
    });
    const operationToken = Symbol("projection-test");

    act(() => {
      result.current.addMessage(user1);
      result.current.addMessage(assistant1);
      result.current.addMessage(user2);
      result.current.addMessage(assistant2);
      result.current.addMessage(editedAssistant);
      result.current.beginAssistantEditContinuationProjection({
        operationToken,
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
        sourceMessageId: buildMessageId("assistant-1"),
        editedMessageId: buildMessageId("assistant-1-edited"),
        carriedMessageIds: [buildMessageId("user-2"), buildMessageId("assistant-2")],
      });
    });

    expect(result.current.activeBranchMessages.map((message) => message.id)).toEqual([
      buildMessageId("user-1"),
      buildMessageId("assistant-1-edited"),
    ]);
    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId("user-1"),
      buildMessageId("assistant-1-edited"),
      buildMessageId("user-2"),
      buildMessageId("assistant-2"),
    ]);
    expect(result.current.saveableMessages.map((message) => message.id)).toEqual([
      buildMessageId("user-1"),
      buildMessageId("assistant-1"),
      buildMessageId("user-2"),
      buildMessageId("assistant-2"),
      buildMessageId("assistant-1-edited"),
    ]);
    expect(result.current.projectedAssistantEditContinuationMessageIds).toEqual(
      new Set([buildMessageId("user-2"), buildMessageId("assistant-2")]),
    );
  });

  it("clears projected carried messages with the matching operation token", () => {
    const { result } = renderHook(() => useChatState());
    const user1 = createTestMessage({ id: "user-1", role: "user", createdAt: "2024-01-01T00:00:00Z" });
    const assistant1 = createTestMessage({
      id: "assistant-1",
      role: "assistant",
      parentChatMessageId: "user-1",
      createdAt: "2024-01-01T00:00:01Z",
    });
    const user2 = createTestMessage({
      id: "user-2",
      role: "user",
      parentChatMessageId: "assistant-1",
      createdAt: "2024-01-01T00:00:02Z",
    });
    const editedAssistant = createTestMessage({
      id: "assistant-1-edited",
      role: "assistant",
      parentChatMessageId: "user-1",
      createdAt: "2024-01-01T00:00:03Z",
    });
    const continuation = createTestMessage({
      id: "assistant-1-continued",
      role: "assistant",
      parentChatMessageId: "user-1",
      createdAt: "2024-01-01T00:00:04Z",
    });
    const operationToken = Symbol("projection-test");

    act(() => {
      result.current.addMessage(user1);
      result.current.addMessage(assistant1);
      result.current.addMessage(user2);
      result.current.addMessage(editedAssistant);
      result.current.beginAssistantEditContinuationProjection({
        operationToken,
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
        sourceMessageId: buildMessageId("assistant-1"),
        editedMessageId: buildMessageId("assistant-1-edited"),
        carriedMessageIds: [buildMessageId("user-2")],
      });
      result.current.addMessage(continuation);
      result.current.clearAssistantEditContinuationProjection(operationToken);
    });

    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId("user-1"),
      buildMessageId("assistant-1-continued"),
    ]);
    expect(result.current.projectedAssistantEditContinuationMessageIds.size).toBe(0);
  });
});

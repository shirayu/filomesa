import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildChatTreeFromMessages } from "@/features/chat/messages/tree";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../../sessions/chatSaveCoordinator";
import { useChatPageHandlers } from "../useChatPageHandlers";
import { createChatPageStateFixture } from "./chatPageStateFixture";

const mockDeleteChatMessage = vi.fn();
vi.mock("@/types/api/sdk.gen", () => ({
  deleteChatMessageApiSessionsSessionIdMessagesMessageIdDelete: (...args: unknown[]) => mockDeleteChatMessage(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

type ChatPageState = Parameters<typeof useChatPageHandlers>[0];

const createState = (
  messages: Message[],
  activeMessageId: MessageId | null,
  currentSessionId?: SessionId,
): ChatPageState => {
  const state = createChatPageStateFixture();
  state.chat.data.messages = messages;
  state.chat.data.allMessages = messages;
  state.chat.data.activeMessageId = activeMessageId;
  state.chat.data.chatTree = buildChatTreeFromMessages(messages);
  state.session.sessionId = currentSessionId;
  state.session.currentSessionId = currentSessionId;
  return state;
};

describe("Delete branch with siblings - Integration Test", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it("should navigate to sibling when deleting current active branch", async () => {
    // Scenario: user -> assistant1, assistant2 (siblings)
    // Delete assistant2 while it's active -> should navigate to assistant1

    const messages: Message[] = [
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
      {
        id: buildMessageId("assistant-2"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 2 (regenerated)" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:02Z",
      },
    ];

    const state = createState(messages, buildMessageId("assistant-2"), buildSessionId("session-1"));
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    const { result } = renderHook(() => useChatPageHandlers(state));

    mockDeleteChatMessage.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("assistant-2"));
    });

    // Should set pending active to assistant-1 (latest sibling)
    expect(state.session.pendingActiveMessageIdAfterDeleteRef.current).toBe(buildMessageId("assistant-1"));
  });

  it("should navigate to sibling's leaf when sibling has descendants", async () => {
    // Scenario: user -> assistant1 -> user2 -> assistant3
    //               -> assistant2 (to be deleted)
    // Delete assistant2 -> should navigate to assistant3 (latest leaf of sibling branch)

    const messages: Message[] = [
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
      {
        id: buildMessageId("user-2"),
        role: "user",
        parts: [{ type: "text", text: "Follow up" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("assistant-1"),
        created_at: "2024-01-01T00:00:02Z",
      },
      {
        id: buildMessageId("assistant-3"),
        role: "assistant",
        parts: [{ type: "text", text: "Response to follow up" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-2"),
        created_at: "2024-01-01T00:00:03Z",
      },
      {
        id: buildMessageId("assistant-2"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 2 (regenerated)" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:04Z",
      },
    ];

    const state = createState(messages, buildMessageId("assistant-2"), buildSessionId("session-1"));
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    const { result } = renderHook(() => useChatPageHandlers(state));

    mockDeleteChatMessage.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("assistant-2"));
    });

    // Should set pending active to assistant-3 (latest leaf of sibling branch)
    expect(state.session.pendingActiveMessageIdAfterDeleteRef.current).toBe(buildMessageId("assistant-3"));
  });

  it("should navigate to parent when deleting the last child", async () => {
    // Scenario: user -> assistant-1 (only child)
    // Delete assistant-1 -> should navigate to user-1

    const messages: Message[] = [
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

    const state = createState(messages, buildMessageId("assistant-1"), buildSessionId("session-1"));
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    const { result } = renderHook(() => useChatPageHandlers(state));

    mockDeleteChatMessage.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("assistant-1"));
    });

    // Should set pending active to user-1 (parent)
    expect(state.session.pendingActiveMessageIdAfterDeleteRef.current).toBe(buildMessageId("user-1"));
  });

  it("should not change active message when deleting non-active sibling", async () => {
    // Scenario: user -> assistant1 (active), assistant2
    // Delete assistant2 -> should NOT change active message

    const messages: Message[] = [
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
      {
        id: buildMessageId("assistant-2"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 2 (regenerated)" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:02Z",
      },
    ];

    const state = createState(messages, buildMessageId("assistant-1"), buildSessionId("session-1"));
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    const { result } = renderHook(() => useChatPageHandlers(state));

    mockDeleteChatMessage.mockResolvedValue({ data: { session_revision: 2 } });

    await act(async () => {
      await result.current.handleDeleteMessage(buildMessageId("assistant-2"));
    });

    // Should NOT set pending active (active message is not being deleted)
    expect(state.session.pendingActiveMessageIdAfterDeleteRef.current).toBeUndefined();
  });
});

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { ChatTreeBuilder, testMessageId } from "@/features/chat/test-utils";
import { buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import {
  type MessageActionCallbacks,
  type MessageActionDependencies,
  useChatMessageActions,
} from "./useChatMessageActions";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
  },
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: vi.fn(),
  }),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("useChatMessageActions - resend payload", () => {
  let mockCallbacks: MessageActionCallbacks;
  let mockDeps: MessageActionDependencies;

  beforeEach(() => {
    vi.clearAllMocks();
    mockCallbacks = {
      addMessage: vi.fn(),
      removeMessage: vi.fn(),
      updateMessageId: vi.fn(),
      applyCanonicalMessage: vi.fn(),
      setActiveMessageId: vi.fn(),
      setResendingMessageId: vi.fn(),
      setMessageOperationState: vi.fn(),
    };

    const treeBuilder = new ChatTreeBuilder();
    treeBuilder.addRoot({ id: "msg-1", role: "user", text: "A", created_at: "2024-01-01T00:00:00Z" });
    treeBuilder.addChild("msg-1", {
      id: "msg-2",
      role: "assistant",
      parts: [{ type: "text", text: "B" }],
      created_at: "2024-01-01T00:00:01Z",
    });
    treeBuilder.addChild("msg-2", {
      id: "msg-3",
      role: "user",
      text: "C",
      created_at: "2024-01-01T00:00:02Z",
    });
    treeBuilder.addChild("msg-3", {
      id: "msg-4",
      role: "assistant",
      parts: [{ type: "text", text: "D" }],
      created_at: "2024-01-01T00:00:03Z",
    });

    const messages: Message[] = [
      {
        id: testMessageId("msg-1"),
        role: "user",
        parts: [{ type: "text", text: "A" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        isStreaming: false,
      },
      {
        id: testMessageId("msg-2"),
        role: "assistant",
        parts: [{ type: "text", text: "B" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: testMessageId("msg-1"),
        created_at: "2024-01-01T00:00:01Z",
        isStreaming: false,
      },
      {
        id: testMessageId("msg-3"),
        role: "user",
        parts: [{ type: "text", text: "C" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: testMessageId("msg-2"),
        created_at: "2024-01-01T00:00:02Z",
        isStreaming: false,
      },
      {
        id: testMessageId("msg-4"),
        role: "assistant",
        parts: [{ type: "text", text: "D" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: testMessageId("msg-3"),
        created_at: "2024-01-01T00:00:03Z",
        isStreaming: false,
      },
    ];

    mockDeps = {
      chatTree: treeBuilder.build(),
      messages,
      isLoading: false,
      isTempMode: false,
      hasUserMessageSubmittedAutomation: false,
      currentSessionId: buildSessionId("session-1"),
      getCurrentBoundaryKey: () => createSessionChatBoundaryKey(buildSessionId("session-1")),
      chatPromptConfig: null,
      executeAssistantStream: vi.fn(),
      buildRequestMessages: vi.fn((history: Message[], current: Message) => [...history, current]),
      deleteMessage: vi.fn(),
      triggerUserMessageSubmitted: vi.fn(),
    };
  });

  it("should send correct payload when resending message in middle of conversation", async () => {
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.resendUserMessage(testMessageId("msg-3"));

    expect(mockDeps.buildRequestMessages).toHaveBeenCalled();
    const buildCall = vi.mocked(mockDeps.buildRequestMessages).mock.calls[0];
    const historyMessages = buildCall[0];
    const currentMessage = buildCall[1];

    expect(historyMessages).toHaveLength(2);
    expect(historyMessages[0].id).toBe(testMessageId("msg-1"));
    expect(extractDisplayText(historyMessages[0])).toBe("A");
    expect(historyMessages[1].id).toBe(testMessageId("msg-2"));
    expect(extractDisplayText(historyMessages[1])).toBe("B");
    expect(extractDisplayText(currentMessage)).toBe("C");
    expect(currentMessage.role).toBe("user");
  });
});

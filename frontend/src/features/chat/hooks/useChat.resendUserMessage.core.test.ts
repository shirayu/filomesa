import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { classifyPersistedActionSaveStatus } from "@/features/chat/facade/persistedActionSaveStatus";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildStreamPersistedStepEvidence } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import { trustedSessionRevision, trustedTokenCount } from "@/types/semantic-types.gen";
import {
  buildResendConversation,
  buildResendMessage,
  resendUserMessageDefaultProps,
  resetResendUserMessageTest,
} from "./useChat.resendUserMessage.testUtils";
import { useChatFacade } from "./useChatFacade";

// Mock react-i18next
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

// Mock useApiErrorHandler
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (_error: unknown, defaultMessage: string) => ({
    message: defaultMessage,
    retryable: false,
    source: "client",
  }),
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) {
        return error.message;
      }
      if (typeof error === "string") {
        return error;
      }
      return defaultMessage;
    },
  }),
}));

// Mock the chatStream service
vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

// Mock the chatSessionService
vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatHistory: vi.fn().mockResolvedValue({ session: { revision: 1 } }),
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";

describe("useChatFacade - resendUserMessage", () => {
  beforeEach(() => {
    resetResendUserMessageTest();
  });

  it("should create sibling message and not duplicate in request", async () => {
    "resend-terminal-saved-visible";
    const { result } = renderHook(() =>
      useChatFacade({
        ...resendUserMessageDefaultProps,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    );

    const { userMessage1, assistantMessage1, userMessage2, assistantMessage2 } = buildResendConversation();

    act(() => {
      result.current.loadMessages([userMessage1, assistantMessage1, userMessage2, assistantMessage2]);
    });

    vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
      const resent = messages.at(-1)!;
      return {
        session: {
          id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          title: null,
          created_at: "",
          last_activity: "",
          revision: trustedSessionRevision(1),
        },
        saved_messages: [
          userMessage1,
          assistantMessage1,
          userMessage2,
          assistantMessage2,
          {
            ...resent,
            id: buildMessageId("user-2-resent"),
          },
        ],
        saved_message_count: 5,
      };
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "New answer" } }] };
      yield { type: "metadata" };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({
        content: "New answer",
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      })
      .mockImplementationOnce(() => {
        const streamMessages = vi.mocked(createChatStream).mock.calls.at(-1)?.[0].messages ?? [];
        const submittedUserId = streamMessages.at(-1)?.id;
        return {
          content: null,
          session_revision: trustedSessionRevision(2),
          persisted_message: {
            id: buildMessageId("assistant-2-resent"),
            parent_chat_message_id: submittedUserId,
          },
          evidence_by_step: {
            [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
              step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
              sessionId: buildSessionId("session-1"),
              sessionRevision: trustedSessionRevision(2),
              messageId: buildMessageId("assistant-2-resent"),
            }),
          },
        };
      });

    let resendResult: Awaited<ReturnType<typeof result.current.resendUserMessage>> | undefined;
    await act(async () => {
      resendResult = await result.current.resendUserMessage(buildMessageId("user-2"));
    });

    // Verify createChatStream was called with correct messages (no duplicates)
    const callArgs = vi.mocked(createChatStream).mock.calls[0]?.[0];
    expect(callArgs?.messages).toBeDefined();

    // Persisted resend sends the raw current message; the backend selects history.
    const requestMessages = callArgs?.messages ?? [];
    expect(requestMessages).toHaveLength(1);

    // Verify the last message is the resent user message (not duplicated)
    const lastMessage = requestMessages[requestMessages.length - 1];
    expect(lastMessage?.role).toBe("user");
    expect(lastMessage?.id).toBe(buildMessageId("user-2-resent"));
    expect(lastMessage?.parent_chat_message_id).toBe(buildMessageId("assistant-1"));
    expect(lastMessage && extractDisplayText(lastMessage)).toBe("Second question");

    // Count how many times "Second question" appears (should be exactly 1)
    const secondQuestionCount = requestMessages.filter((msg) => extractDisplayText(msg) === "Second question").length;
    expect(secondQuestionCount).toBe(1);

    // Verify new assistant message was added to the active branch.
    const newAssistantMessage = [...result.current.messages].reverse().find((message) => message.role === "assistant");
    expect(newAssistantMessage).toBeTruthy();
    expect(newAssistantMessage && extractDisplayText(newAssistantMessage)).toBe("New answer");
    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.resendingMessageId).toBe(null);
    expect(result.current.messageOperationState).toEqual({ type: "idle" });
    expect(result.current.activeMessageId).toBe(newAssistantMessage?.id);
    expect(result.current.messages.map((message) => extractDisplayText(message))).toEqual([
      "First question",
      "First answer",
      "Second question",
      "New answer",
    ]);
    expect(result.current.messages.at(-1)).toMatchObject({
      role: "assistant",
      parent_chat_message_id: buildMessageId("user-2-resent"),
      isStreaming: false,
    });

    // Saved proof: the same regression verifies the persisted-action outcome
    // binds the canonical resent user and persisted assistant targets, and that
    // the save-status classifier accepts it for the current session.
    expect(resendResult).toMatchObject({
      status: "saved",
      actionKind: "resend-user-message",
      expectedMessageIdByStep: {
        [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: buildMessageId("user-2-resent"),
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildMessageId("assistant-2-resent"),
      },
      evidenceByStep: {
        [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: { messageId: buildMessageId("user-2-resent") },
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: { messageId: buildMessageId("assistant-2-resent") },
      },
    });
    expect(
      classifyPersistedActionSaveStatus({
        outcome: resendResult,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("saved");
  });

  it("should set resending state correctly", async () => {
    const { result } = renderHook(() =>
      useChatFacade({
        ...resendUserMessageDefaultProps,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    );

    const { userMessage1, assistantMessage1, userMessage2, assistantMessage2 } = buildResendConversation();
    const savedResentMessage = { ...userMessage2, id: buildMessageId("user-2-resent-state") };

    act(() => {
      result.current.loadMessages([userMessage1, assistantMessage1, userMessage2, assistantMessage2]);
    });

    vi.mocked(chatSessionService.saveSession).mockResolvedValue({
      session: {
        id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        title: null,
        created_at: "",
        last_activity: "",
        revision: trustedSessionRevision(1),
      },
      saved_messages: [userMessage1, assistantMessage1, userMessage2, assistantMessage2, savedResentMessage],
      saved_message_count: 5,
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "Response" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({
      content: "Response",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    // Execute resend operation
    await act(async () => {
      await result.current.resendUserMessage(buildMessageId("user-2"));
    });

    // After completion, resendingMessageId should be cleared
    expect(result.current.resendingMessageId).toBe(null);
  });

  it("should work in temp mode without saving", async () => {
    const { result } = renderHook(() => useChatFacade({ ...resendUserMessageDefaultProps, isTempMode: true }));

    const userMessage = buildResendMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Question" }],
      parent_chat_message_id: null,
    });

    act(() => {
      result.current.loadMessages([userMessage]);
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "Answer" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({
      content: "Answer",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.resendUserMessage(buildMessageId("user-1"));
    });

    // Should not call saveSession in temp mode
    expect(chatSessionService.saveSession).not.toHaveBeenCalled();

    // But should still create sibling and generate response
    expect(result.current.messages.length).toBeGreaterThan(1);
  });
});

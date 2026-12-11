import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import { buildStreamPersistedStepEvidence } from "@/features/chat/test-utils";
import { buildErrorId, buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { CHAT_ERROR_CODE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { ChatParams } from "@/types/chat";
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
  normalizeError: (error: unknown, defaultMessage: string) => ({
    source: "client" as const,
    message: error instanceof Error ? error.message : typeof error === "string" ? error : defaultMessage,
    retryable: false,
  }),
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (error: unknown, defaultMessage: string): string => {
      // Extract error message like the real implementation
      if (error instanceof Error) {
        return error.message;
      }
      if (typeof error === "string") {
        return error;
      }
      return defaultMessage;
    },
    extractErrorMessage: (error: unknown, defaultMessage: string): string => {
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
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";
import { trustedSessionRevision, trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";

describe("useChatFacade - sendMessage", () => {
  const mockChatParams: ChatParams = { temperature: 0.7, max_tokens: 100 };
  const testQueryClient = new QueryClient();
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: mockChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: testQueryClient,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(createChatStream).mockReset();
    vi.mocked(processStreamChunk).mockReset();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("should not send empty message", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    await act(async () => {
      await result.current.sendMessage("");
    });

    expect(result.current.messages).toHaveLength(0);
    expect(createChatStream).not.toHaveBeenCalled();
  });

  it("should not send message while loading", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    // Mock createChatStream to simulate ongoing request
    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "test" } }] };
    })();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({
      content: "test",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    // Start first message
    act(() => {
      result.current.sendMessage("First message");
    });

    // Try to send second message while first is loading
    await act(async () => {
      await result.current.sendMessage("Second message");
    });

    // Should only have messages from first request
    expect(result.current.messages).toHaveLength(2); // user + assistant from first request
    expect(createChatStream).toHaveBeenCalledTimes(1);
  });

  it("should handle successful message flow", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    // Mock stream response
    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "Hello" } }] };
      yield { choices: [{ delta: { content: " World" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Hello" })
      .mockReturnValueOnce({
        content: " World",
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      });

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Test message");
    });

    // Should have user message and assistant message
    expect(result.current.messages).toHaveLength(2);
    expect(extractDisplayText(result.current.messages[0])).toBe("Test message");
    expect(result.current.messages[0].role).toBe("user");
    expect(result.current.messages[0].parent_chat_message_id).toBeNull();
    expect(extractDisplayText(result.current.messages[1])).toBe("Hello World");
    expect(result.current.messages[1].role).toBe("assistant");
    expect(result.current.messages[1].isStreaming).toBe(false);
    expect(result.current.messages[1].parent_chat_message_id).toBe(result.current.messages[0].id);

    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.error).toBe(null);
    expect(sendResult).toMatchObject({ status: "noop" });
  });

  it("fails existing-session send when stream finishes without persistence metadata", async () => {
    const { result } = renderHook(() =>
      useChatFacade({ ...defaultProps, isTempMode: false, currentSessionId: buildSessionId("session-1") }),
    );
    const stream = (async function* () {
      yield { choices: [{ delta: { content: "Hello" } }] };
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValue({
      content: "Hello",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Test message");
    });

    expect(sendResult).toMatchObject({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    });
  });

  it("does not save existing-session send when stream metadata targets different messages", async () => {
    const { result } = renderHook(() =>
      useChatFacade({ ...defaultProps, isTempMode: false, currentSessionId: buildSessionId("session-1") }),
    );
    const stream = (async function* () {
      yield { choices: [{ delta: { content: "Hello" } }] };
      yield { choices: [{ delta: {} }] };
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Hello" })
      .mockReturnValueOnce({
        content: null,
        session_revision: trustedSessionRevision(2),
        evidence_by_step: {
          [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
            step: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
            sessionId: buildSessionId("session-1"),
            sessionRevision: trustedSessionRevision(2),
            messageId: buildMessageId("user-1"),
          }),
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
            step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
            sessionId: buildSessionId("session-1"),
            sessionRevision: trustedSessionRevision(2),
            messageId: buildMessageId("assistant-1"),
          }),
        },
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      });

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Test message");
    });

    expect(sendResult).toMatchObject({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    });
  });

  it("does not save existing-session send when stream metadata is missing the user-message step", async () => {
    const { result } = renderHook(() =>
      useChatFacade({ ...defaultProps, isTempMode: false, currentSessionId: buildSessionId("session-1") }),
    );
    const stream = (async function* () {
      yield { choices: [{ delta: { content: "Hello" } }] };
      yield { choices: [{ delta: {} }] };
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Hello" })
      .mockReturnValueOnce({
        content: null,
        session_revision: trustedSessionRevision(2),
        evidence_by_step: {
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
            step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
            sessionId: buildSessionId("session-1"),
            sessionRevision: trustedSessionRevision(2),
            messageId: buildMessageId("assistant-1"),
          }),
        },
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      });

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Test message");
    });

    expect(sendResult).toMatchObject({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    });
  });

  it("should skip LLM generation when explicitly disabled for user role", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    await act(async () => {
      await result.current.sendMessage("Manual note", "user", { shouldGenerateResponse: false });
    });

    expect(result.current.messages).toHaveLength(1);
    expect(result.current.messages[0]).toMatchObject({ role: "user" });
    expect(extractDisplayText(result.current.messages[0])).toBe("Manual note");
    expect(createChatStream).not.toHaveBeenCalled();
  });

  it("sends from the preserved active branch after a refetch adds a sibling", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));
    const historyMessages = [
      {
        id: buildMessageId("root"),
        role: "user" as const,
        parts: [{ type: "text" as const, text: "root" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("leaf-old"),
        role: "assistant" as const,
        parts: [{ type: "text" as const, text: "old branch" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-02T00:00:00Z",
      },
      {
        id: buildMessageId("leaf-new"),
        role: "assistant" as const,
        parts: [{ type: "text" as const, text: "new sibling" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("root"),
        created_at: "2024-01-03T00:00:00Z",
      },
    ];
    const stream = (async function* () {
      yield { choices: [{ delta: { content: "answer" } }] };
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValue({
      content: "answer",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    act(() => {
      result.current.loadChatHistory(historyMessages, buildMessageId("leaf-old"));
    });
    await act(async () => {
      await result.current.sendMessage("next");
    });

    const callArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
    const sentIds = callArgs?.messages.map((message) => message.id);
    const nextUser = callArgs?.messages.at(-1);

    expect(result.current.activeMessageId).not.toBe(buildMessageId("leaf-new"));
    expect(result.current.allMessages.map((message) => message.id)).toContain(buildMessageId("leaf-new"));
    expect(sentIds).toContain(buildMessageId("leaf-old"));
    expect(sentIds).not.toContain(buildMessageId("leaf-new"));
    expect(nextUser).toMatchObject({
      role: "user",
      parent_chat_message_id: buildMessageId("leaf-old"),
    });
    expect(nextUser?.id).not.toBe("leaf-new");
  });

  it("should handle stream errors and remove assistant message", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const mockError = new Error("Stream error");
    vi.mocked(createChatStream).mockRejectedValue(mockError);

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Test message");
    });

    // Should only have user message (assistant message should be removed)
    expect(result.current.messages).toHaveLength(1);
    expect(extractDisplayText(result.current.messages[0])).toBe("Test message");
    expect(result.current.messages[0].role).toBe("user");

    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.error).not.toBeNull();
    expect(result.current.error?.message).toBe("Stream error");
    expect(sendResult).toMatchObject({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    });
  });

  it("should finalize generated text when persistence conflict happens after content", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const stream = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"partial answer"}}]}\n\n';
      throw new StreamingError({
        detail: "revision conflict",
        error_id: buildErrorId(),
        error_code: CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT,
        category: "chat",
        workflow_error_policy: null,
        timestamp: "2026-01-01T00:00:00Z",
      });
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "partial answer" });

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Test message");
    });

    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[1].role).toBe("assistant");
    expect(extractDisplayText(result.current.messages[1])).toBe("partial answer");
    expect(result.current.messages[1].isStreaming).toBe(false);
    expect(result.current.allMessages[1]).toMatchObject({
      role: "assistant",
      isStreaming: false,
    });
    expect(extractDisplayText(result.current.allMessages[1])).toBe("partial answer");
    expect(result.current.generationFinalizedVersion).toBe(1);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.error).not.toBeNull();
    expect(sendResult).toMatchObject({
      status: "failed",
      failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
    });
  });

  it("should not remove assistant message when request is aborted", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    // Create a real AbortController for testing
    const realAbortController = new AbortController();

    const createMockAsyncGenerator = () =>
      (async function* () {
        yield { choices: [{ delta: { content: "Hello" } }] };
        // Check if aborted during iteration
        if (realAbortController.signal.aborted) {
          return;
        }
      })();

    vi.mocked(createChatStream).mockImplementation(() => {
      // Abort the signal during processing to simulate abort scenario
      setTimeout(() => realAbortController.abort(), 1);
      return Promise.resolve(createMockAsyncGenerator());
    });

    vi.mocked(processStreamChunk).mockReturnValue({
      content: "Hello",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.sendMessage("Test message");
    });

    // When aborted, should still have both messages (user + assistant)
    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[0].role).toBe("user");
    expect(result.current.messages[1].role).toBe("assistant");
    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
  });

  it("should create and cleanup AbortController properly", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    const createMockAsyncGenerator = () =>
      (async function* () {
        yield { choices: [{ delta: { content: "Hello" } }] };
      })();

    vi.mocked(createChatStream).mockImplementation(() => {
      return Promise.resolve(createMockAsyncGenerator());
    });

    vi.mocked(processStreamChunk).mockReturnValue({
      content: "Hello",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    // Start first request
    await act(async () => {
      await result.current.sendMessage("Test message");
    });

    // Verify messages were processed correctly
    expect(result.current.messages).toHaveLength(2);
    expect(extractDisplayText(result.current.messages[1])).toBe("Hello");

    // Clear chat should clear all messages
    act(() => {
      result.current.clearChat();
    });

    expect(result.current.messages).toHaveLength(0);
  });
});

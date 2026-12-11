import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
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
  createAssistantContinuationStream: vi.fn(),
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

import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";

describe("useChatFacade - continueAssistantMessage", () => {
  const mockChatParams: ChatParams = {
    temperature: 0.7,
    max_tokens: 100,
  };

  const testQueryClient = new QueryClient();
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: mockChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: testQueryClient,
  };

  let messageCounter = 0;
  const buildMessage = (overrides: Partial<Message> & { text?: string }): Message => {
    const { text, ...rest } = overrides;
    return {
      id: overrides.id ?? buildMessageId(`msg-${messageCounter++}`),
      role: overrides.role ?? "user",
      parts: [{ type: "text", text: text ?? "" }],
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: new Date().toISOString(),
      isStreaming: false,
      ...rest,
    };
  };

  const buildConversation = () => {
    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Question" }],
      parent_chat_message_id: null,
    });
    const assistantMessage = buildMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parts: [{ type: "text", text: "Partial answer" }],
      parent_chat_message_id: buildMessageId("user-1"),
    });
    return { userMessage, assistantMessage };
  };

  beforeEach(() => {
    messageCounter = 0;
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    // Suppress console errors during tests
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("should not apply before_assistant template when continuing", async () => {
    const config: ChatPromptConfig = {
      manual_prompt_template: {
        before_assistant: "Think step by step: ",
      },
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));
    const { userMessage, assistantMessage } = buildConversation();

    act(() => {
      result.current.loadMessages([userMessage, assistantMessage]);
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: " continued" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: " continued",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        signal: new AbortController().signal,
      });
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    expect(callArgs?.messages).toHaveLength(2);
    const [firstMessage, secondMessage] = callArgs?.messages ?? [];
    expect(firstMessage).toMatchObject({ role: "user" });
    expect(firstMessage && extractDisplayText(firstMessage)).toBe("Question");
    expect(secondMessage).toMatchObject({ role: "assistant" });
    expect(secondMessage && extractDisplayText(secondMessage)).toBe("Partial answer");

    const lastMessage = callArgs?.messages?.[callArgs.messages.length - 1];
    expect(lastMessage?.role).toBe("assistant");
    expect(lastMessage && extractDisplayText(lastMessage)).not.toContain("Think step by step");
  });

  it("applies history_message_count trimming to continuation requests, like other request types", async () => {
    const config: ChatPromptConfig = {
      history_message_count: 1,
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));

    const oldUserMessage = buildMessage({
      id: buildMessageId("old-user"),
      role: "user",
      parts: [{ type: "text", text: "Old question" }],
      parent_chat_message_id: null,
    });
    const oldAssistantMessage = buildMessage({
      id: buildMessageId("old-assistant"),
      role: "assistant",
      parts: [{ type: "text", text: "Old answer" }],
      parent_chat_message_id: buildMessageId("old-user"),
    });
    const { userMessage, assistantMessage } = buildConversation();

    act(() => {
      result.current.loadMessages([
        oldUserMessage,
        oldAssistantMessage,
        { ...userMessage, parent_chat_message_id: buildMessageId("old-assistant") },
        assistantMessage,
      ]);
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: " continued" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: " continued",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        signal: new AbortController().signal,
      });
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    const messageTexts = (callArgs?.messages ?? []).map((message) => extractDisplayText(message));
    expect(messageTexts).not.toContain("Old question");
    expect(messageTexts).toContain("Old answer");
    expect(messageTexts).toContain("Question");
  });

  it("should copy initial content from source message", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));
    const { userMessage, assistantMessage } = buildConversation();

    act(() => {
      result.current.loadMessages([userMessage, assistantMessage]);
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: " more" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: " more",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        signal: new AbortController().signal,
      });
    });

    const newMessage = result.current.messages[result.current.messages.length - 1];
    expect(extractDisplayText(newMessage)).toBe("Partial answer more");
    expect(newMessage.parent_chat_message_id).toBe(buildMessageId("user-1"));
    expect(newMessage.isStreaming).toBe(false);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.activeMessageId).toBe(newMessage.id);
    expect(result.current.messages.map((message) => extractDisplayText(message))).toEqual([
      "Question",
      "Partial answer more",
    ]);
  });

  it("should use edited content when continuing with edits", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));

    // Create initial messages: "This is a pen."
    const userMessage: Message = {
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "What is this?" }],
      created_at: new Date().toISOString(),
      parent_chat_message_id: null,
      session_id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
    };

    const assistantMessage: Message = {
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parts: [{ type: "text", text: "This is a pen." }],
      created_at: new Date().toISOString(),
      parent_chat_message_id: buildMessageId("user-1"),
      session_id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    };

    act(() => {
      result.current.loadMessages([userMessage, assistantMessage]);
    });

    // Mock stream to generate " a ball." after "This is"
    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: " a ball." } }] };
    })();

    vi.mocked(createChatStream).mockClear(); // Clear previous calls
    vi.mocked(createChatStream).mockResolvedValueOnce(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: " a ball.",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    // Continue with edited content "This is"
    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        editedContent: "This is",
        signal: new AbortController().signal,
      });
    });

    // The new message should contain "This is a ball." (edited content + generated continuation)
    const newMessage = result.current.messages[result.current.messages.length - 1];
    expect(extractDisplayText(newMessage)).toBe("This is a ball.");
    expect(newMessage.parent_chat_message_id).toBe(buildMessageId("user-1"));

    // Verify the stream was created
    expect(vi.mocked(createChatStream)).toHaveBeenCalled();
  });
});

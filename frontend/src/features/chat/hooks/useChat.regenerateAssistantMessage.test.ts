import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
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
    saveSession: vi.fn(),
  },
}));

import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";

describe("useChatFacade - regenerateAssistantMessage", () => {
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
      parts: [{ type: "text", text: "Original question" }],
      parent_chat_message_id: null,
    });
    const assistantMessage = buildMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parts: [{ type: "text", text: "Original answer" }],
      parent_chat_message_id: buildMessageId("user-1"),
    });
    return { userMessage, assistantMessage };
  };

  beforeEach(() => {
    messageCounter = 0;
    vi.clearAllMocks();
    // Suppress console errors during tests
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("should stream a new assistant response and reset regenerating state", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));
    const { userMessage, assistantMessage } = buildConversation();

    act(() => {
      result.current.loadMessages([userMessage, assistantMessage]);
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: "Improved" } }] };
      yield { choices: [{ delta: { content: " response" } }] };
    })();

    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Improved" })
      .mockReturnValueOnce({
        content: " response",
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      });

    await act(async () => {
      await result.current.regenerateAssistantMessage(buildMessageId("assistant-1"));
    });

    expect(result.current.regeneratingMessageId).toBe(null);
    expect(result.current.isLoading).toBe(false);

    const latestMessage = result.current.messages[result.current.messages.length - 1];
    expect(latestMessage.role).toBe("assistant");
    expect(extractDisplayText(latestMessage)).toBe("Improved response");
    expect(latestMessage.parent_chat_message_id).toBe(buildMessageId("user-1"));
    expect(latestMessage.isStreaming).toBe(false);
    expect(latestMessage.generation_request?.model).toBe("gpt-3.5-turbo");
    expect(result.current.streamingMessageId).toBe(null);
    expect(result.current.activeMessageId).toBe(latestMessage.id);
    expect(result.current.messages.map((message) => extractDisplayText(message))).toEqual([
      "Original question",
      "Improved response",
    ]);
    expect(result.current.allMessages.map((message) => extractDisplayText(message))).toEqual([
      "Original question",
      "Original answer",
      "Improved response",
    ]);
  });

  it("should reject and remove temporary assistant message on failure", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));
    const { userMessage, assistantMessage } = buildConversation();

    act(() => {
      result.current.loadMessages([userMessage, assistantMessage]);
    });

    const streamError = new Error("Regenerate failed");
    vi.mocked(createChatStream).mockRejectedValue(streamError);

    await expect(
      act(async () => {
        await result.current.regenerateAssistantMessage(buildMessageId("assistant-1"));
      }),
    ).rejects.toThrow("Regenerate failed");

    expect(result.current.regeneratingMessageId).toBe(null);
    expect(result.current.messages).toHaveLength(2);
    expect(result.current.messages[1]).toMatchObject({
      id: buildMessageId("assistant-1"),
      parts: [{ type: "text", text: "Original answer" }],
    });
    expect(result.current.error).toBe(null);
  });

  it("should apply workflow chat_prompt_config patch to regenerate request messages", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.regenerate.prompt-template"),
      name: "Regenerate prompt template patch",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              type: "step.set.chat_prompt_config",
              params: {
                patch: {
                  history_message_count: 2,
                  manual_prompt_template: {
                    before_user: "[user]",
                    after_user: "[/user]",
                  },
                },
              },
            },
          ],
        },
      ],
    };

    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        automationWorkflows: [workflow],
      }),
    );
    const messages = [
      buildMessage({ id: buildMessageId("user-1"), role: "user", text: "Q1", parent_chat_message_id: null }),
      buildMessage({
        id: buildMessageId("assistant-1"),
        role: "assistant",
        text: "A1",
        parent_chat_message_id: buildMessageId("user-1"),
      }),
      buildMessage({
        id: buildMessageId("user-2"),
        role: "user",
        text: "Q2",
        parent_chat_message_id: buildMessageId("assistant-1"),
      }),
      buildMessage({
        id: buildMessageId("assistant-2"),
        role: "assistant",
        text: "A2",
        parent_chat_message_id: buildMessageId("user-2"),
      }),
      buildMessage({
        id: buildMessageId("user-3"),
        role: "user",
        text: "Q3",
        parent_chat_message_id: buildMessageId("assistant-2"),
      }),
      buildMessage({
        id: buildMessageId("assistant-3"),
        role: "assistant",
        text: "A3",
        parent_chat_message_id: buildMessageId("user-3"),
      }),
    ];

    act(() => {
      result.current.loadMessages(messages);
    });

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.regenerateAssistantMessage(buildMessageId("assistant-3"));
    });

    const streamArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
    expect(streamArgs).toBeTruthy();
    expect(streamArgs?.messages).toHaveLength(3);
    const [msg0, msg1] = streamArgs?.messages ?? [];
    expect(msg0).toMatchObject({ role: "user" });
    expect(msg0 && extractDisplayText(msg0)).toBe("[user]Q2[/user]");
    expect(msg1).toMatchObject({ role: "assistant" });
    expect(msg1 && extractDisplayText(msg1)).toBe("A2");
    expect(streamArgs?.messages?.[2]).toMatchObject({
      role: "user",
      parts: [{ type: "text", text: "[user]Q3[/user]" }],
    });
  });
});

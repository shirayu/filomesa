import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import minimalWorkflowFixture from "@/features/chat/automation/__fixtures__/minimal_workflow.json";
import { normalizeWorkflowDefinition } from "@/features/chat/automation/usecases.validation";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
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

describe("useChatFacade - sendMessage prompt config", () => {
  const mockChatParams: ChatParams = { temperature: 0.7, max_tokens: 100 };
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

  beforeEach(() => {
    messageCounter = 0;
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it.each([
    { label: "unspecified", count: undefined, selectedIds: ["h1", "h3", "h4", "h5"] },
    { label: "zero", count: 0, selectedIds: [] },
    { label: "one", count: 1, selectedIds: ["h5"] },
    { label: "odd", count: 3, selectedIds: ["h3", "h4", "h5"] },
    { label: "even", count: 2, selectedIds: ["h4", "h5"] },
    { label: "more than available", count: 7, selectedIds: ["h1", "h3", "h4", "h5"] },
  ])(
    "keeps selected temporary history and sends only raw current content for saved $label chats",
    async ({ count, selectedIds }) => {
      const history = [
        { id: "h1", role: "user", text: "active question", parentId: null, timestamp: "2026-01-01T00:00:00Z" },
        {
          id: "inactive",
          role: "assistant",
          text: "inactive answer",
          parentId: "h1",
          timestamp: "2026-01-01T00:01:00Z",
        },
        { id: "h3", role: "assistant", text: "active answer", parentId: "h1", timestamp: "2026-01-01T00:02:00Z" },
        { id: "h4", role: "user", text: "follow-up", parentId: "h3", timestamp: "2026-01-01T00:03:00Z" },
        { id: "h5", role: "assistant", text: "follow-up answer", parentId: "h4", timestamp: "2026-01-01T00:04:00Z" },
      ] as const;
      const expectedById = new Map<string, { role: Message["role"]; text: string }>(
        history.map(({ id, role, text }) => [id, { role, text }]),
      );

      for (const chatKind of ["saved", "temporary"] as const) {
        const sessionId = chatKind === "saved" ? buildSessionId("saved-active-branch") : null;
        if (sessionId) seedSessionRevisionForTest(sessionId, 1);
        const { result } = renderHook(() =>
          useChatFacade({
            ...defaultProps,
            ...(count === undefined ? {} : { chatPromptConfig: { history_message_count: count } }),
            isTempMode: chatKind === "temporary",
            currentSessionId: sessionId ?? undefined,
          }),
        );

        act(() => {
          result.current.loadMessages(
            history.map(({ id, role, text, parentId, timestamp }) =>
              buildMessage({
                id: buildMessageId(id),
                role,
                text,
                parent_chat_message_id: parentId === null ? null : buildMessageId(parentId),
                session_id: sessionId,
                created_at: timestamp,
              }),
            ),
          );
        });

        vi.mocked(createChatStream).mockResolvedValue((async function* () {})());
        vi.mocked(processStreamChunk).mockReturnValue({ content: null });

        await act(async () => {
          await result.current.sendMessage("current question");
        });

        const callArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
        expect(
          callArgs?.messages?.map((message) => ({
            role: message.role,
            text: extractDisplayText(message),
          })),
        ).toEqual(
          chatKind === "saved"
            ? [{ role: "user", text: "current question" }]
            : [...selectedIds.map((id) => expectedById.get(id)), { role: "user", text: "current question" }],
        );
        expect(callArgs).not.toHaveProperty("contextSelection");
        expect(callArgs?.chatPromptConfig).toEqual(count === undefined ? null : { history_message_count: count });
      }
    },
  );

  it("should limit history based on prompt config", async () => {
    const config: ChatPromptConfig = { history_message_count: 1 };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));

    act(() => {
      result.current.loadMessages([
        buildMessage({ id: buildMessageId("h1"), role: "user", text: "first user", parent_chat_message_id: null }),
        buildMessage({
          id: buildMessageId("h2"),
          role: "assistant",
          parts: [{ type: "text", text: "first assistant" }],
          parent_chat_message_id: buildMessageId("h1"),
        }),
      ]);
    });

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.sendMessage("latest");
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    expect(callArgs).toBeTruthy();
    expect(callArgs?.messages).toHaveLength(2);
    expect(callArgs?.messages?.[0]).toMatchObject({ id: buildMessageId("h2") });
    const secondMessage = callArgs?.messages?.[1];
    expect(secondMessage && extractDisplayText(secondMessage)).toBe("latest");
  });

  it("should wrap messages with manual prompt template", async () => {
    const config: ChatPromptConfig = {
      manual_prompt_template: {
        before_user: "<<",
        after_user: ">>",
      },
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.sendMessage("prompt");
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    const firstMessage = callArgs?.messages?.[0];
    expect(firstMessage && extractDisplayText(firstMessage)).toBe("<<prompt>>");
  });

  it("should add before_assistant as a separate assistant message", async () => {
    const config: ChatPromptConfig = {
      manual_prompt_template: {
        before_assistant: "Let me think step by step...",
      },
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.sendMessage("What is 2+2?");
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    expect(callArgs?.messages).toHaveLength(2);
    const [firstMessage, secondMessage] = callArgs?.messages ?? [];
    expect(firstMessage).toMatchObject({ role: "user" });
    expect(firstMessage && extractDisplayText(firstMessage)).toBe("What is 2+2?");
    expect(secondMessage).toMatchObject({ role: "assistant" });
    expect(secondMessage && extractDisplayText(secondMessage)).toBe("Let me think step by step...");
  });

  it("should not add before_assistant when it is empty", async () => {
    const config: ChatPromptConfig = {
      manual_prompt_template: {
        before_assistant: "",
      },
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.sendMessage("Hello");
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    expect(callArgs?.messages).toHaveLength(1);
    const firstMessage = callArgs?.messages?.[0];
    expect(firstMessage).toMatchObject({ role: "user" });
    expect(firstMessage && extractDisplayText(firstMessage)).toBe("Hello");
  });

  it("should combine before_assistant with other template fields", async () => {
    const config: ChatPromptConfig = {
      manual_prompt_template: {
        before_user: "[User]: ",
        after_user: " [/User]",
        before_assistant: "[Assistant]: ",
      },
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.sendMessage("Hello");
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    expect(callArgs?.messages).toHaveLength(2);
    const [firstMessage, secondMessage] = callArgs?.messages ?? [];
    expect(firstMessage).toMatchObject({ role: "user" });
    expect(firstMessage && extractDisplayText(firstMessage)).toBe("[User]: Hello [/User]");
    expect(secondMessage).toMatchObject({ role: "assistant" });
    expect(secondMessage && extractDisplayText(secondMessage)).toBe("[Assistant]: ");
  });

  it("should add before_assistant after history messages", async () => {
    const config: ChatPromptConfig = {
      history_message_count: 2,
      manual_prompt_template: {
        before_assistant: "Continuing...",
      },
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, chatPromptConfig: config }));

    act(() => {
      result.current.loadMessages([
        buildMessage({ id: buildMessageId("h1"), role: "user", text: "First", parent_chat_message_id: null }),
        buildMessage({
          id: buildMessageId("h2"),
          role: "assistant",
          parts: [{ type: "text", text: "Response 1" }],
          parent_chat_message_id: buildMessageId("h1"),
        }),
      ]);
    });

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.sendMessage("Second");
    });

    const callArgs = vi.mocked(createChatStream).mock.calls[vi.mocked(createChatStream).mock.calls.length - 1]?.[0];
    expect(callArgs?.messages).toHaveLength(4); // 2 history + 1 new user + 1 before_assistant
    expect(callArgs?.messages?.[0]).toMatchObject({ id: buildMessageId("h1"), role: "user" });
    expect(callArgs?.messages?.[1]).toMatchObject({ id: buildMessageId("h2"), role: "assistant" });
    const thirdMessage = callArgs?.messages?.[2];
    const fourthMessage = callArgs?.messages?.[3];
    expect(thirdMessage).toMatchObject({ role: "user" });
    expect(thirdMessage && extractDisplayText(thirdMessage)).toBe("Second");
    expect(fourthMessage).toMatchObject({ role: "assistant" });
    expect(fourthMessage && extractDisplayText(fourthMessage)).toBe("Continuing...");
  });

  it("should apply Gate1 minimal workflow fixture to outgoing params and prompt config", async () => {
    const workflow = normalizeWorkflowDefinition(minimalWorkflowFixture);
    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        automationWorkflows: [workflow],
      }),
    );

    const mockAsyncGenerator = (async function* () {})();
    vi.mocked(createChatStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.sendMessage("Gate1 fixture test");
    });

    const streamArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
    expect(streamArgs).toBeTruthy();
    expect(streamArgs?.chatParams).toMatchObject({
      temperature: 0.2,
      max_completion_tokens: 256,
      top_p: 0.85,
      frequency_penalty: 0.1,
      presence_penalty: 0.2,
      n: 1,
      seed: 42,
      logit_bias: { "198": -1 },
      logprobs: true,
      top_logprobs: 3,
    });
    expect(streamArgs?.chatParams.max_tokens).toBeNull();
    expect(streamArgs?.messages).toHaveLength(3);
    expect(streamArgs?.messages?.[0]).toMatchObject({
      role: "system",
      parts: [{ type: "text", text: "[system gpt-3.5-turbo][/system]" }],
    });
    expect(streamArgs?.messages?.[1]).toMatchObject({
      role: "user",
      parts: [{ type: "text", text: "[user]Gate1 fixture test[/user]" }],
    });
    expect(streamArgs?.messages?.[2]).toMatchObject({
      role: "assistant",
      parts: [{ type: "text", text: "[assistant]" }],
    });

    const assistantMessage = result.current.messages.find((message) => message.role === "assistant");
    expect(assistantMessage?.generation_request?.chat_params).toMatchObject({
      temperature: 0.2,
      max_completion_tokens: 256,
      top_p: 0.85,
      frequency_penalty: 0.1,
      presence_penalty: 0.2,
      n: 1,
      seed: 42,
      logit_bias: { "198": -1 },
      logprobs: true,
      top_logprobs: 3,
      max_tokens: null,
    });
    expect(assistantMessage?.generation_request?.chat_prompt_config).toEqual({
      history_message_count: 7,
      manual_prompt_template: {
        before_system: "[system gpt-3.5-turbo]",
        after_system: "[/system]",
        before_user: "[user]",
        after_user: "[/user]",
        before_assistant: "[assistant]",
      },
    });
  });
});

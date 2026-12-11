import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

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
      if (error instanceof Error) return error.message;
      if (typeof error === "string") return error;
      return defaultMessage;
    },
  }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createAssistantContinuationStream: vi.fn(),
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatHistory: vi.fn().mockResolvedValue({ session: { revision: 1 } }),
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

import {
  createAssistantContinuationStream,
  createChatStream,
  processStreamChunk,
} from "@/features/chat/streaming/chatStream";

describe("useChatFacade - continuation workflow patches", () => {
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: { temperature: 0.7, max_tokens: 100 } satisfies ChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: new QueryClient(),
  };

  const buildMessage = (overrides: Partial<Message> & { text: string }): Message => ({
    id: overrides.id ?? buildMessageId("message-1"),
    role: overrides.role ?? "user",
    parts: [{ type: "text", text: overrides.text }],
    session_id: null,
    user_id: null,
    parent_chat_message_id: null,
    created_at: new Date().toISOString(),
    isStreaming: false,
    ...overrides,
  });

  const buildConversation = () => ({
    userMessage: buildMessage({ id: buildMessageId("user-1"), role: "user", text: "Question" }),
    assistantMessage: buildMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      text: "Partial answer",
      parent_chat_message_id: buildMessageId("user-1"),
    }),
  });

  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("should apply workflow prompt template and history count when continuing", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.continue.prompt-template"),
      name: "Continue prompt template patch",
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
                  manual_prompt_template: { before_user: "[u]", after_user: "[/u]", before_assistant: "[a]" },
                },
              },
            },
          ],
        },
      ],
    };
    const { result } = renderHook(() => useChatFacade({ ...defaultProps, automationWorkflows: [workflow] }));
    const messages = [
      buildMessage({ id: buildMessageId("user-1"), role: "user", text: "Q1" }),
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
    vi.mocked(createChatStream).mockResolvedValue((async function* () {})());
    vi.mocked(processStreamChunk).mockReturnValue({ content: null });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-3"),
        signal: new AbortController().signal,
      });
    });

    const callArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
    expect(callArgs?.messages).toHaveLength(4);
    const [msg0, msg1, msg2, msg3] = callArgs?.messages ?? [];
    expect(msg0).toMatchObject({ role: "user" });
    expect(msg0 && extractDisplayText(msg0)).toBe("[u]Q2[/u]");
    expect(msg1).toMatchObject({ role: "assistant" });
    expect(msg1 && extractDisplayText(msg1)).toBe("A2");
    expect(msg2).toMatchObject({ role: "user" });
    expect(msg2 && extractDisplayText(msg2)).toBe("[u]Q3[/u]");
    expect(msg3).toMatchObject({ role: "assistant" });
    expect(msg3 && extractDisplayText(msg3)).toBe("A3");
  });

  it("uses the persisted continuation API and leaves canonical graph replacement to runtime history", async () => {
    const { result } = renderHook(() =>
      useChatFacade({ ...defaultProps, currentSessionId: buildSessionId("session-1") }),
    );
    const { userMessage, assistantMessage } = buildConversation();
    act(() => {
      result.current.loadMessages([
        { ...userMessage, session_id: buildSessionId("session-1") },
        { ...assistantMessage, session_id: buildSessionId("session-1") },
      ]);
    });
    vi.mocked(createAssistantContinuationStream).mockResolvedValue(
      (async function* () {
        yield { choices: [{ delta: { content: " suffix" } }] };
        yield { type: "metadata" };
      })(),
    );
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({
        content: " suffix",
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      })
      .mockReturnValueOnce({
        content: null,
        persisted_message: {
          id: buildMessageId("persisted-continuation"),
          parent_chat_message_id: buildMessageId("user-1"),
          continuation_source_message_id: null,
          deleted_source_message_id: buildMessageId("assistant-1"),
        },
      });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        deleteSourceAfterContinue: true,
        signal: new AbortController().signal,
      });
    });

    expect(createAssistantContinuationStream).toHaveBeenCalledWith(
      expect.objectContaining({
        sessionId: buildSessionId("session-1"),
        sourceMessageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        deleteSourceAfterContinue: true,
        providerRequestPatch: expect.not.objectContaining({ request_messages_mode: expect.anything() }),
      }),
    );
    const unchangedPatch = vi.mocked(createAssistantContinuationStream).mock.calls[0]?.[0].providerRequestPatch;
    expect(unchangedPatch?.request_messages).toBeUndefined();
    expect(createChatStream).not.toHaveBeenCalled();
    expect(result.current.messages.map((message) => message.id)).not.toContain(buildMessageId("assistant-1"));
    const continuedMessage = result.current.messages.at(-1);
    expect(extractDisplayText(continuedMessage!)).toBe("Edited prefix suffix");
    expect(continuedMessage?.parent_chat_message_id).toBe(buildMessageId("user-1"));
    expect(continuedMessage?.continuation_source_message_id).toBe(buildMessageId("assistant-1"));
  });

  it("sends workflow appended request messages as provider-only continuation patch", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.continue.request-context"),
      name: "Continue request message append",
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
              type: "step.append.request_message",
              params: { role: "assistant", content_template: "workflow-only assistant" },
            },
          ],
        },
      ],
    };
    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        currentSessionId: buildSessionId("session-1"),
        automationWorkflows: [workflow],
      }),
    );
    const { userMessage, assistantMessage } = buildConversation();
    act(() => {
      result.current.loadMessages([
        { ...userMessage, session_id: buildSessionId("session-1") },
        { ...assistantMessage, session_id: buildSessionId("session-1") },
      ]);
    });
    vi.mocked(createAssistantContinuationStream).mockResolvedValue(
      (async function* () {
        yield { choices: [{ delta: { content: " suffix" } }] };
      })(),
    );
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: " suffix",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        signal: new AbortController().signal,
      });
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(createAssistantContinuationStream).toHaveBeenCalledWith(
      expect.objectContaining({
        sourceMessageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        providerRequestPatch: expect.objectContaining({
          request_messages_mode: "append",
          request_messages: [{ role: "assistant", parts: [{ type: "text", text: "workflow-only assistant" }] }],
        }),
      }),
    );
  });

  it("sends only the workflow replacement messages as the continuation patch for replace mode, never the re-serialized history", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("trigger.chat.before_stream_start.continue.request-context.replace"),
      name: "Continue request message replace",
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
              type: "step.set.request_context",
              params: {
                request_messages: [
                  {
                    role: "user",
                    text_content: "replacement only",
                    parts: [{ type: "text", text: "replacement only" }],
                  },
                ],
              },
            },
          ],
        },
      ],
    };
    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        currentSessionId: buildSessionId("session-1"),
        automationWorkflows: [workflow],
      }),
    );
    const { userMessage, assistantMessage } = buildConversation();
    act(() => {
      result.current.loadMessages([
        { ...userMessage, session_id: buildSessionId("session-1") },
        { ...assistantMessage, session_id: buildSessionId("session-1") },
      ]);
    });
    vi.mocked(createAssistantContinuationStream).mockResolvedValue(
      (async function* () {
        yield { choices: [{ delta: { content: " suffix" } }] };
      })(),
    );
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: " suffix",
      generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
    });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        signal: new AbortController().signal,
      });
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(createAssistantContinuationStream).toHaveBeenCalledWith(
      expect.objectContaining({
        sourceMessageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        providerRequestPatch: expect.objectContaining({
          request_messages_mode: "replace",
          request_messages: [{ role: "user", parts: [{ type: "text", text: "replacement only" }] }],
        }),
      }),
    );
  });
});

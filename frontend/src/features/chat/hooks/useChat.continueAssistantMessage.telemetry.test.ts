import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { trustedDurationMilliseconds, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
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

describe("useChatFacade - continuation telemetry", () => {
  const testQueryClient = new QueryClient();
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: { temperature: 0.7, max_tokens: 100 } satisfies ChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient: testQueryClient,
  };

  const buildMessage = (overrides: Partial<Message> & { text?: string }): Message => {
    const { text, ...rest } = overrides;
    return {
      id: overrides.id ?? buildMessageId("msg-1"),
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
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("keeps persisted continuation telemetry instead of replacing it with the local draft", async () => {
    const { result } = renderHook(() =>
      useChatFacade({
        ...defaultProps,
        currentSessionId: buildSessionId("session-1"),
      }),
    );
    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Question" }],
    });
    const assistantMessage = buildMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parts: [{ type: "text", text: "Partial answer" }],
      parent_chat_message_id: buildMessageId("user-1"),
    });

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
      .mockReturnValueOnce({ content: " suffix" })
      .mockReturnValueOnce({
        content: null,
        generation_telemetry: {
          time_to_first_token_ms: trustedDurationMilliseconds(88),
          part_telemetry: {
            "persisted-answer-part": { source: "answer" },
          },
          transition_telemetry: null,
        },
        persisted_message: {
          id: buildMessageId("persisted-continuation"),
          parent_chat_message_id: buildMessageId("user-1"),
          continuation_source_message_id: buildMessageId("assistant-1"),
          deleted_source_message_id: null,
        },
      });

    await act(async () => {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        signal: new AbortController().signal,
      });
    });

    expect(createChatStream).not.toHaveBeenCalled();
    const continuedMessage = result.current.messages.at(-1);
    expect(continuedMessage?.id).not.toBe(buildMessageId("persisted-continuation"));
    expect(continuedMessage?.generation_telemetry).toEqual({
      time_to_first_token_ms: 88,
      part_telemetry: {
        "persisted-answer-part": { source: "answer" },
      },
      transition_telemetry: null,
    });
  });
});

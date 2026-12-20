import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { CHAT_BOUNDARY_KEYS } from "../shared/chatBoundaryKey";
import { useChatFacade } from "./useChatFacade";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (_error: unknown, defaultMessage: string) => ({
    source: "client" as const,
    message: defaultMessage,
    retryable: false,
  }),
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (_error: unknown, defaultMessage: string) => defaultMessage,
    extractErrorMessage: (_error: unknown, defaultMessage: string) => defaultMessage,
  }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

const buildMessage = (id: string, role: Message["role"], text: string, parentId: string | null): Message => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: parentId ? buildMessageId(parentId) : null,
  created_at: "2026-01-01T00:00:00Z",
  isStreaming: false,
});

const messages = [
  buildMessage("user-1", "user", "First question", null),
  buildMessage("assistant-1", "assistant", "First answer", "user-1"),
  buildMessage("user-2", "user", "Second question", "assistant-1"),
  buildMessage("assistant-2", "assistant", "Second answer", "user-2"),
];

const testQueryClient = new QueryClient();

const runOperation = async (operation: string, chatParams: ChatParams) => {
  const runWithModelLeaseCall = vi.fn();
  const runWithModelLease = async <T>(
    model: ReturnType<typeof trustedWireModelId>,
    execute: () => Promise<T>,
    options?: { startIfStopped?: boolean },
  ): Promise<T> => {
    runWithModelLeaseCall(model, execute, options);
    return execute();
  };
  const { result } = renderHook(() =>
    useChatFacade({
      selectedModel: trustedWireModelId("test-model"),
      chatParams,
      chatPromptConfig: { history_message_count: 3 },
      isTempMode: true,
      onSessionGone: vi.fn(),
      queryClient: testQueryClient,
      runWithModelLease,
    }),
  );
  act(() => result.current.loadMessages(messages));
  vi.mocked(createChatStream).mockResolvedValue((async function* () {})());
  vi.mocked(processStreamChunk).mockReturnValue({ content: null });

  await act(async () => {
    if (operation === "send") {
      await result.current.sendMessage("New question");
    } else if (operation === "resend") {
      await result.current.resendUserMessage(buildMessageId("user-2"));
    } else if (operation === "regenerate") {
      await result.current.regenerateAssistantMessage(buildMessageId("assistant-2"));
    } else if (operation === "edit-submit") {
      await result.current.editMessage({
        source: messages[2],
        textContent: "Edited question",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: CHAT_BOUNDARY_KEYS.temp,
      });
    } else {
      await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-2"),
        signal: new AbortController().signal,
      });
    }
  });
  return runWithModelLeaseCall;
};

describe("chat generation parameter propagation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it.each([
    {
      operation: "send",
      chatParams: {
        temperature: 0.11,
        top_p: 0.12,
        frequency_penalty: 0.13,
        presence_penalty: 0.14,
        max_completion_tokens: 111,
        seed: 101,
      },
      expected: {
        temperature: 0.11,
        top_p: 0.12,
        frequency_penalty: 0.13,
        presence_penalty: 0.14,
        max_completion_tokens: 111,
        seed: 101,
      },
    },
    {
      operation: "resend",
      chatParams: {
        temperature: 0.21,
        top_p: 0.22,
        frequency_penalty: 0.23,
        presence_penalty: 0.24,
        max_completion_tokens: 222,
        seed: 202,
      },
      expected: {
        temperature: 0.21,
        top_p: 0.22,
        frequency_penalty: 0.23,
        presence_penalty: 0.24,
        max_completion_tokens: 222,
        seed: 202,
      },
    },
    {
      operation: "regenerate",
      chatParams: {
        temperature: 0.31,
        top_p: 0.32,
        frequency_penalty: 0.33,
        presence_penalty: 0.34,
        max_completion_tokens: 333,
        seed: 303,
      },
      expected: {
        temperature: 0.31,
        top_p: 0.32,
        frequency_penalty: 0.33,
        presence_penalty: 0.34,
        max_completion_tokens: 333,
        seed: 303,
      },
    },
    {
      operation: "edit-submit",
      chatParams: {
        temperature: 0.41,
        top_p: 0.42,
        frequency_penalty: 0.43,
        presence_penalty: 0.44,
        max_completion_tokens: 444,
        seed: 404,
      },
      expected: {
        temperature: 0.41,
        top_p: 0.42,
        frequency_penalty: 0.43,
        presence_penalty: 0.44,
        max_completion_tokens: 444,
        seed: 404,
      },
    },
    {
      operation: "continue",
      chatParams: {
        temperature: 0.51,
        top_p: 0.52,
        frequency_penalty: 0.53,
        presence_penalty: 0.54,
        max_completion_tokens: 555,
        seed: 505,
      },
      expected: {
        temperature: 0.51,
        top_p: 0.52,
        frequency_penalty: 0.53,
        presence_penalty: 0.54,
        max_completion_tokens: 555,
        seed: 505,
      },
    },
  ] satisfies Array<{ operation: string; chatParams: ChatParams; expected: ChatParams }>)(
    "$operation passes all composer parameters and the selected history range to the stream boundary",
    async ({ operation, chatParams, expected }) => {
      const runWithModelLease = await runOperation(operation, chatParams);
      expect(runWithModelLease).toHaveBeenCalledOnce();
      expect(runWithModelLease).toHaveBeenCalledWith(trustedWireModelId("test-model"), expect.any(Function), {
        startIfStopped: false,
      });
      const streamArgs = vi.mocked(createChatStream).mock.calls.at(-1)?.[0];
      expect(streamArgs?.chatParams).toEqual(expected);
      expect(streamArgs?.chatPromptConfig).toEqual({ history_message_count: 3 });
    },
  );

  it("passes JSON Schema through a user-message resend", async () => {
    const responseFormat = {
      type: "json_schema",
      json_schema: { name: "response", schema: { type: "object", properties: { ok: { type: "boolean" } } } },
    } as const;

    await runOperation("resend", { response_format: responseFormat });

    expect(vi.mocked(createChatStream).mock.calls.at(-1)?.[0].chatParams.response_format).toEqual(responseFormat);
  });
});

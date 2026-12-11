import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: vi.fn((_error: unknown, fallback: string) => fallback),
    extractErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
  }),
}));

const { createChatStream, processStreamChunk } = await import("@/features/chat/streaming/chatStream");

const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

describe("useChatStreaming pause and resume", () => {
  let callbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
    callbacks = {
      onContentUpdate: vi.fn(),
      onReasoningUpdate: vi.fn(),
      onInitializeStreamBuffer: vi.fn(),
      onReasoningPartIdAssigned: vi.fn(),
      onFinish: vi.fn(),
      onError: vi.fn(),
      onRemoveMessage: vi.fn(),
      setIsLoading: vi.fn(),
      setStreamingMessageId: vi.fn(),
      setRegeneratingMessageId: vi.fn(),
      setMessageOperationState: vi.fn(),
    };
  });

  it("pauses chunk processing until resume is called", async () => {
    let releaseSecondChunk = () => {};
    const secondChunkReady = new Promise<void>((resolve) => {
      releaseSecondChunk = resolve;
    });

    const stream = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"A"}}]}\n\n';
      await secondChunkReady;
      yield 'data: {"choices":[{"delta":{"content":"B"}}]}\n\n';
    })();

    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "A" }).mockReturnValueOnce({ content: "B" });

    const { result } = renderHook(() => useChatStreaming(callbacks));

    const requestMessages: Message[] = [
      {
        id: buildMessageId("msg-1"),
        role: "user",
        parts: [{ type: "text", text: "Test" }],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        isStreaming: false,
      },
    ];

    const run = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages,
      requestBuilder: { historyMessages: [], latestMessage: requestMessages[0]! },
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    await vi.waitFor(() => {
      expect(callbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "A");
    });

    result.current.pause();
    releaseSecondChunk();
    await Promise.resolve();
    await Promise.resolve();

    expect(callbacks.onContentUpdate).not.toHaveBeenCalledWith(buildMessageId("assistant-1"), "AB");
    expect(callbacks.onFinish).not.toHaveBeenCalled();

    result.current.resume();
    await run;

    expect(callbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "AB");
    expect(callbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-1"),
      expect.objectContaining({
        generation_request: expect.objectContaining({
          model: "test-model",
          chat_params: { temperature: 0.7 },
        }),
      }),
    );
  });
});

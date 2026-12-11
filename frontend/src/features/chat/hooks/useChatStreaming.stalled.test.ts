import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createStalledStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";
import { STREAM_IDLE_TIMEOUT_MS } from "./useChatStreaming.loop";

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

const { mockNormalizeError } = vi.hoisted(() => ({
  mockNormalizeError: vi.fn((_error: unknown, fallback: string) => ({
    source: "client" as const,
    message:
      typeof _error === "object" && _error !== null && "message" in _error && typeof _error.message === "string"
        ? _error.message
        : fallback,
    retryable: false,
  })),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: mockNormalizeError,
  useApiErrorHandler: () => ({
    normalizeError: mockNormalizeError,
    handleError: vi.fn((_error: unknown, fallback: string) => fallback),
    extractErrorMessage: vi.fn((_error: unknown, fallback: string) => fallback),
  }),
}));

const { createChatStream, processStreamChunk } = await import("@/features/chat/streaming/chatStream");
const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

describe("useChatStreaming - stalled stream reproduction", () => {
  let callbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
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

  afterEach(() => {
    vi.useRealTimers();
  });

  it("times out, reports an error, and cleans up when the stream stalls after a partial chunk", async () => {
    vi.mocked(createChatStream).mockResolvedValue(createStalledStreamGenerator());
    vi.mocked(processStreamChunk).mockReturnValue({ content: "partial" });

    const { result } = renderHook(() => useChatStreaming(callbacks));

    let settled = false;
    const run = result.current
      .executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-stalled"),
        requestSource: defaultRequestSource,
      })
      .finally(() => {
        settled = true;
      });

    await vi.advanceTimersByTimeAsync(0);
    await Promise.resolve();

    expect(callbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-stalled"), "partial");

    await vi.advanceTimersByTimeAsync(STREAM_IDLE_TIMEOUT_MS);
    await run;

    expect(settled).toBe(true);
    expect(callbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-stalled"),
      expect.objectContaining({ final_content: "partial", final_reasoning: "" }),
    );
    expect(callbacks.onError).toHaveBeenCalledWith(
      expect.objectContaining({
        source: "stream",
        message: expect.stringContaining("Stream stalled"),
      }),
    );
    expect(callbacks.onRemoveMessage).not.toHaveBeenCalled();
    expect(callbacks.setIsLoading).toHaveBeenCalledWith(true);
    expect(callbacks.setIsLoading).toHaveBeenCalledWith(false);
    expect(callbacks.setStreamingMessageId).toHaveBeenCalledWith(buildMessageId("assistant-stalled"));
    expect(callbacks.setStreamingMessageId).toHaveBeenCalledWith(null);
  });
});

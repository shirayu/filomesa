import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMockStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
import { createLocalStreamLifecycle } from "../sessions/localStreamLifecycle";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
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
  },
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: vi.fn((_error: unknown, fallback: string) => ({
    source: "client" as const,
    message: fallback,
    retryable: false,
  })),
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

describe("useChatStreaming cleanup", () => {
  let mockCallbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    mockCallbacks = {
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

  it("should reset state after stream completes", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"Test"}}]}\n\n']);

    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "Test" });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-10", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-9"),
      requestSource: defaultRequestSource,
      regeneratingSourceMessageId: buildMessageId("source-4"),
    });

    expect(mockCallbacks.setIsLoading).toHaveBeenCalledWith(false);
    expect(mockCallbacks.setStreamingMessageId).toHaveBeenCalledWith(null);
    expect(mockCallbacks.setRegeneratingMessageId).toHaveBeenCalledWith(expect.any(Function));
    expect(mockCallbacks.setMessageOperationState).toHaveBeenCalledWith(expect.any(Function));
  });

  it("publishes local stream termination after loading state cleanup", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"Test"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "Test" });

    const sessionId = buildSessionId("session-cleanup-order");
    const localStreamLifecycle = createLocalStreamLifecycle();
    mockCallbacks.localStreamLifecycle = localStreamLifecycle;
    const loadingStates: boolean[] = [];
    mockCallbacks.setIsLoading = vi.fn((loading) => {
      loadingStates.push(loading);
      if (!loading) {
        expect(localStreamLifecycle.snapshot(sessionId).activeEpisodeCount).toBe(1);
      }
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      sessionId,
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-cleanup-order", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-cleanup-order"),
      requestSource: defaultRequestSource,
    });

    expect(loadingStates).toEqual([true, false]);
    expect(localStreamLifecycle.snapshot(sessionId).activeEpisodeCount).toBe(0);
  });
});

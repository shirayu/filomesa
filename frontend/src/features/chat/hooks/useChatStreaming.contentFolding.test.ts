import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMockStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { overlayStreamBuffers } from "./selectors/chatSelectors";
import { useChatStreamBuffers } from "./useChatStreamBuffers";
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

const { createAssistantContinuationStream, createChatStream, processStreamChunk } = await import(
  "@/features/chat/streaming/chatStream"
);
const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

describe("useChatStreaming content folding", () => {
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

  it.each([true, false])(
    "keeps prefilled text visible while waiting for the first chunk (continuation=%s)",
    async (continuation) => {
      const assistant = createTestMessage({ id: "prefilled-assistant", role: "assistant", text: "Edited prefix" });
      const assistantId = buildMessageId("prefilled-assistant");
      let releaseStream!: () => void;
      let markStreamRequested!: () => void;
      const waitingForStream = new Promise<void>((resolve) => {
        releaseStream = resolve;
      });
      const streamRequested = new Promise<void>((resolve) => {
        markStreamRequested = resolve;
      });
      const createStream = async () => {
        markStreamRequested();
        await waitingForStream;
        return createMockStreamGenerator(['data: {"choices":[{"delta":{"content":" continued"}}]}\n\n']);
      };
      vi.mocked(createAssistantContinuationStream).mockImplementation(createStream);
      vi.mocked(createChatStream).mockImplementation(createStream);
      vi.mocked(processStreamChunk).mockReturnValue({ content: " continued" });
      const { result } = renderHook(() => {
        const buffers = useChatStreamBuffers();
        const streaming = useChatStreaming({
          ...mockCallbacks,
          onInitializeStreamBuffer: buffers.initializeStreamBuffer,
          onContentUpdate: buffers.updateMessageContentBuffer,
        });
        return { streaming, visible: overlayStreamBuffers([assistant], buffers.streamBuffers) };
      });
      seedSessionRevisionForTest(buildSessionId("session-1"), 1);
      let execution!: ReturnType<typeof result.current.streaming.executeStream>;
      await act(async () => {
        execution = result.current.streaming.executeStream({
          selectedModel: trustedWireModelId("test-model"),
          chatParams: { temperature: 0.7 },
          requestMessages: [],
          requestBuilder: {
            historyMessages: [],
            latestMessage: createTestMessage({ id: "prefill-parent", role: "user", text: "test" }),
          },
          assistantMessageId: assistantId,
          requestSource: defaultRequestSource,
          sessionId: buildSessionId("session-1"),
          initialContent: "Edited prefix",
          continuationSourceMessageId: continuation ? buildMessageId("source-1") : undefined,
        });
        await streamRequested;
      });
      try {
        expect(result.current.visible[0]?.parts).toEqual([
          expect.objectContaining({ type: "text", text: "Edited prefix" }),
        ]);
      } finally {
        await act(async () => {
          releaseStream();
          await execution;
        });
      }
      expect(result.current.visible[0]?.parts).toEqual([
        expect.objectContaining({ type: "text", text: "Edited prefix continued" }),
      ]);
    },
  );

  it("should fold continuation prefix repeat during live streaming", async () => {
    const mockStream = createMockStreamGenerator([
      'data: {"choices":[{"delta":{"content":"Info is meaningful"}}]}\n\n',
    ]);

    vi.mocked(createAssistantContinuationStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: "Info is meaningful",
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-4", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-continuation"),
      requestSource: defaultRequestSource,
      sessionId: buildSessionId("session-1"),
      initialContent: "Info is",
      continuationSourceMessageId: buildMessageId("source-1"),
    });

    expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(
      buildMessageId("assistant-continuation"),
      "Info is meaningful",
    );
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-continuation"),
      expect.objectContaining({
        final_content: "Info is meaningful",
      }),
    );
  });

  it("should keep initial content append mode for non-continuation streams", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"abc plus"}}]}\n\n']);

    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: "abc plus",
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-5", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-prefill"),
      requestSource: defaultRequestSource,
      initialContent: "abc",
    });

    expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-prefill"), "abcabc plus");
  });

  it("should only fold overlap against continuation prefix once", async () => {
    const mockStream = createMockStreamGenerator([
      'data: {"choices":[{"delta":{"content":"bc"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"def"}}]}\n\n',
    ]);

    vi.mocked(createAssistantContinuationStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "bc" }).mockReturnValueOnce({ content: "def" });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-6", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-partial-overlap"),
      requestSource: defaultRequestSource,
      sessionId: buildSessionId("session-1"),
      initialContent: "abc",
      continuationSourceMessageId: buildMessageId("source-1"),
    });

    expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-partial-overlap"), "abc");
    expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-partial-overlap"), "abcdef");
  });
});

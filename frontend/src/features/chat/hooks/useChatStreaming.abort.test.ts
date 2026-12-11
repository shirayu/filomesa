import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { createMockStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";
import type { StreamFinalState } from "./useChatStreaming.automation";
import { recoverAbortedSessionRevision } from "./useChatStreaming.revisionGateway";

// Mock the chat stream service
vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("./useChatStreaming.automation", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./useChatStreaming.automation")>();
  return {
    ...actual,
    finalizeStreamAutomationRuntime: vi.fn().mockResolvedValue({
      interactions: [],
      composerActions: [],
      debugTrace: [],
      selectedWorkflowIds: [],
    }),
  };
});

vi.mock("./useChatStreaming.streamExecution.helpers", async (importOriginal) => {
  const actual = await importOriginal<typeof import("./useChatStreaming.streamExecution.helpers")>();
  return { ...actual };
});

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
}));

// Mock useApiErrorHandler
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
const { finalizeStreamAutomationRuntime } = await import("./useChatStreaming.automation");
const streamExecutionHelpers = await import("./useChatStreaming.streamExecution.helpers");
const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

describe("useChatStreaming - abort", () => {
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

  it("should abort ongoing stream", async () => {
    const mockStream = createMockStreamGenerator([
      'data: {"choices":[{"delta":{"content":"First"}}]}\n\n',
      'data: {"choices":[{"delta":{"content":"Second"}}]}\n\n',
    ]);

    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "First" }).mockReturnValueOnce({ content: "Second" });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    // Start stream
    const streamPromise = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-8"),
      requestSource: defaultRequestSource,
    });

    // Abort immediately
    result.current.abort();

    await streamPromise;

    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-8"),
      expect.objectContaining({
        generation_result: expect.objectContaining({
          finish_reason: "aborted",
        }),
      }),
    );
    expect(mockCallbacks.onError).not.toHaveBeenCalled();
  });

  it("should preserve reasoning text when stream throws abort error mid-reasoning", async () => {
    // Simulate the real-browser scenario: the fetch stream throws an AbortError
    // when the AbortController is aborted while for-await is waiting for the next chunk.
    let resolveFirstChunkProcessed!: () => void;
    const firstChunkProcessed = new Promise<void>((resolve) => {
      resolveFirstChunkProcessed = resolve;
    });

    // Reset to clear any leftover once-queue from previous tests
    vi.mocked(processStreamChunk).mockReset();
    vi.mocked(processStreamChunk).mockImplementationOnce(() => {
      resolveFirstChunkProcessed(); // Signal that reasoning chunk was processed
      return { content: null, reasoningContent: "Step 1" };
    });

    // The generator captures the real AbortSignal so it can react to abort()
    let capturedAbortSignal: AbortSignal | null = null;
    const generator = (async function* () {
      yield {}; // First chunk – triggers processStreamChunk → reasoning accumulated
      // Simulate what a fetch stream does when abort fires mid-read
      await new Promise<never>((_, reject) => {
        capturedAbortSignal?.addEventListener("abort", () => {
          reject(new DOMException("The user aborted a request.", "AbortError"));
        });
      });
    })();

    vi.mocked(createChatStream).mockImplementation(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(generator);
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    const streamPromise = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-abort-reasoning"),
      requestSource: defaultRequestSource,
    });

    // Wait until the reasoning chunk has been processed, then abort.
    // This fires the AbortSignal → the generator throws → for-await propagates it.
    await firstChunkProcessed;
    result.current.abort();

    await streamPromise;

    expect(mockCallbacks.onReasoningUpdate).toHaveBeenCalledWith(buildMessageId("assistant-abort-reasoning"), "Step 1");
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-abort-reasoning"),
      expect.objectContaining({
        generation_result: expect.objectContaining({
          finish_reason: "aborted",
        }),
      }),
    );
  });

  it("should recover session revision after commit-partial abort before later mutation", async () => {
    let resolveFirstChunkProcessed!: () => void;
    const firstChunkProcessed = new Promise<void>((resolve) => {
      resolveFirstChunkProcessed = resolve;
    });

    vi.mocked(processStreamChunk).mockReset();
    vi.mocked(processStreamChunk).mockImplementationOnce(() => {
      resolveFirstChunkProcessed();
      return { content: "Partial" };
    });

    let capturedAbortSignal: AbortSignal | null = null;
    const generator = (async function* () {
      yield {};
      await new Promise<never>((_, reject) => {
        capturedAbortSignal?.addEventListener("abort", () => {
          reject(new DOMException("The user aborted a request.", "AbortError"));
        });
      });
    })();

    vi.mocked(createChatStream).mockImplementation(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(generator);
    });

    const recoverSessionRevision = vi.fn().mockResolvedValue(5);
    const callbacks = { ...mockCallbacks, recoverSessionRevision };
    seedSessionRevisionForTest(buildSessionId("session-1"), 3);

    const { result } = renderHook(() => useChatStreaming(callbacks));
    const streamPromise = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [
        {
          id: buildMessageId("msg-1"),
          role: "user",
          parts: [{ type: "text", text: "hello" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
          isStreaming: false,
        },
      ],
      requestBuilder: {
        historyMessages: [],
        latestMessage: {
          id: buildMessageId("msg-1"),
          role: "user",
          parts: [{ type: "text", text: "hello" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
          isStreaming: false,
        },
      },
      sessionId: buildSessionId("session-1"),
      assistantMessageId: buildMessageId("assistant-recovery"),
      requestSource: defaultRequestSource,
    });

    await firstChunkProcessed;
    result.current.abort();
    await streamPromise;

    expect(recoverSessionRevision).toHaveBeenCalledWith(buildSessionId("session-1"));
    await expect(
      runPersistedSessionMutation(buildSessionId("session-1"), async (expectedRevision) => expectedRevision),
    ).resolves.toBe(5);
  });

  it("should register commit-partial abort recovery when the revision is unknown", async () => {
    const recoverSessionRevision = vi.fn().mockResolvedValue(8);
    const callbacks = { ...mockCallbacks, recoverSessionRevision };

    await recoverAbortedSessionRevision({
      options: {
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-3", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-recovery"),
        requestSource: defaultRequestSource,
        sessionId: buildSessionId("session-1"),
      },
      callbacks,
      streamStatus: "aborted",
      partialContent: "Partial",
      partialReasoning: "",
    });

    expect(recoverSessionRevision).toHaveBeenCalledWith(buildSessionId("session-1"));
    await expect(
      runPersistedSessionMutation(buildSessionId("session-1"), async (expectedRevision) => expectedRevision),
    ).resolves.toBe(8);
  });

  it("should handle abort when no stream is active", () => {
    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    expect(() => {
      result.current.abort();
    }).not.toThrow();
  });

  it("should include reasoning part in assistantMessagePayload when aborted mid-reasoning", async () => {
    vi.mocked(processStreamChunk).mockReset();

    let resolveFirstChunk!: () => void;
    const firstChunkReady = new Promise<void>((resolve) => {
      resolveFirstChunk = resolve;
    });

    vi.mocked(processStreamChunk).mockImplementationOnce(() => {
      resolveFirstChunk();
      return { content: null, reasoningContent: "partial reasoning" };
    });

    let capturedAbortSignal: AbortSignal | null = null;
    const generator = (async function* () {
      yield {};
      await new Promise<never>((_, reject) => {
        capturedAbortSignal?.addEventListener("abort", () => {
          reject(new DOMException("The user aborted a request.", "AbortError"));
        });
      });
    })();

    vi.mocked(createChatStream).mockImplementation(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(generator);
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    const streamPromise = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-4", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-abort-parts"),
      requestSource: defaultRequestSource,
    });

    await firstChunkReady;
    result.current.abort();
    await streamPromise;

    expect(finalizeStreamAutomationRuntime).toHaveBeenCalledTimes(1);
    const capturedFinalState: StreamFinalState = vi.mocked(finalizeStreamAutomationRuntime).mock.calls[0][3];
    expect(capturedFinalState.assistantMessagePayload).not.toBeNull();
    const parts = capturedFinalState.assistantMessagePayload!.parts;
    const reasoningPart = parts.find((p) => p.type === "reasoning");
    expect(reasoningPart).toMatchObject({ type: "reasoning", thinking: "partial reasoning" });
    expect(reasoningPart).toHaveProperty("id");
  });

  it("should include both reasoning and answer parts in assistantMessagePayload when aborted after answer starts", async () => {
    vi.mocked(processStreamChunk).mockReset();

    let resolveSecondChunk!: () => void;
    const secondChunkReady = new Promise<void>((resolve) => {
      resolveSecondChunk = resolve;
    });

    vi.mocked(processStreamChunk)
      .mockImplementationOnce(() => ({ content: null, reasoningContent: "thinking..." }))
      .mockImplementationOnce(() => {
        resolveSecondChunk();
        return { content: "answer", reasoningContent: null };
      });

    let capturedAbortSignal: AbortSignal | null = null;
    const generator = (async function* () {
      yield {};
      yield {};
      await new Promise<never>((_, reject) => {
        capturedAbortSignal?.addEventListener("abort", () => {
          reject(new DOMException("The user aborted a request.", "AbortError"));
        });
      });
    })();

    vi.mocked(createChatStream).mockImplementation(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(generator);
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    const streamPromise = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-5", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-abort-both-parts"),
      requestSource: defaultRequestSource,
    });

    await secondChunkReady;
    result.current.abort();
    await streamPromise;

    expect(finalizeStreamAutomationRuntime).toHaveBeenCalledTimes(1);
    const capturedFinalState: StreamFinalState = vi.mocked(finalizeStreamAutomationRuntime).mock.calls[0][3];
    expect(capturedFinalState.assistantMessagePayload).not.toBeNull();
    const parts = capturedFinalState.assistantMessagePayload!.parts;

    const reasoningPart = parts.find((p) => p.type === "reasoning");
    const textPart = parts.find((p) => p.type === "text");
    expect(reasoningPart).toMatchObject({ type: "reasoning", thinking: "thinking..." });
    expect(reasoningPart).toHaveProperty("id");
    expect(textPart).toMatchObject({ type: "text", text: "answer" });
    expect(textPart).toHaveProperty("id");
  });

  it("should fall back to id-less parts and log console.error when abort post-processing throws", async () => {
    vi.mocked(processStreamChunk).mockReset();

    let resolveFirstChunk!: () => void;
    const firstChunkReady = new Promise<void>((resolve) => {
      resolveFirstChunk = resolve;
    });

    vi.mocked(processStreamChunk).mockImplementationOnce(() => {
      resolveFirstChunk();
      return { content: null, reasoningContent: "thinking..." };
    });

    let capturedAbortSignal: AbortSignal | null = null;
    const generator = (async function* () {
      yield {};
      await new Promise<never>((_, reject) => {
        capturedAbortSignal?.addEventListener("abort", () => {
          reject(new DOMException("The user aborted a request.", "AbortError"));
        });
      });
    })();

    vi.mocked(createChatStream).mockImplementation(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(generator);
    });

    const processingError = new TypeError("crypto.randomUUID is not a function");
    vi.spyOn(streamExecutionHelpers, "buildAbortTelemetry").mockImplementationOnce(() => {
      throw processingError;
    });
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    const streamPromise = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-6", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-abort-fallback"),
      requestSource: defaultRequestSource,
    });

    await firstChunkReady;
    result.current.abort();
    await streamPromise;

    expect(consoleErrorSpy).toHaveBeenCalledWith("Failed to build abort telemetry/parts:", processingError);

    expect(finalizeStreamAutomationRuntime).toHaveBeenCalledTimes(1);
    const capturedFinalState: StreamFinalState = vi.mocked(finalizeStreamAutomationRuntime).mock.calls[0][3];
    expect(capturedFinalState.assistantMessagePayload).not.toBeNull();
    const parts = capturedFinalState.assistantMessagePayload!.parts;
    expect(parts).toContainEqual(expect.objectContaining({ type: "reasoning", thinking: "thinking..." }));
    // Fallback field `parts ` does not have `id` field
    const reasoningPart = parts.find((p) => p.type === "reasoning");
    expect(reasoningPart).not.toHaveProperty("id");
  });
});

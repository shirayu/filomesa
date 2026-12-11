import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, runPersistedSessionMutation } from "../sessions/chatSaveCoordinator";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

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

const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

const createCallbacks = (): StreamingCallbacks => ({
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
});

describe("useChatStreaming abort recovery failure", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it("finishes aborted partial delivery when commit-partial revision recovery fails", async () => {
    let resolveFirstChunkProcessed!: () => void;
    const firstChunkProcessed = new Promise<void>((resolve) => {
      resolveFirstChunkProcessed = resolve;
    });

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

    const recoverSessionRevision = vi
      .fn()
      .mockResolvedValueOnce(3)
      .mockRejectedValueOnce(new Error("history refetch failed"));
    const callbacks = { ...createCallbacks(), recoverSessionRevision };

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
      assistantMessageId: buildMessageId("assistant-recovery-failure"),
      requestSource: defaultRequestSource,
    });

    await firstChunkProcessed;
    result.current.abort();

    await expect(streamPromise).resolves.toEqual(
      expect.objectContaining({
        finalContent: "Partial",
        streamStatus: "aborted",
      }),
    );
    expect(recoverSessionRevision).toHaveBeenCalledTimes(2);
    expect(callbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-recovery-failure"),
      expect.objectContaining({
        final_content: "Partial",
        generation_result: expect.objectContaining({ finish_reason: "aborted" }),
      }),
    );
    expect(finalizeStreamAutomationRuntime).toHaveBeenCalledTimes(1);
    await expect(
      runPersistedSessionMutation(buildSessionId("session-1"), async (expectedRevision) => expectedRevision),
    ).rejects.toThrow();
  });
});

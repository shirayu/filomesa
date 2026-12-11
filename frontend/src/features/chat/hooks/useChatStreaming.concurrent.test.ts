import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

// Mock the chat stream service
vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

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
const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

const makeCallbacks = (): StreamingCallbacks => ({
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

describe("useChatStreaming - concurrent streams isolation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("pause on one message ID does not affect a concurrent stream on a different message ID", async () => {
    // Stream A: pauses after first chunk via workflow; Stream B starts after A is paused
    // and runs on a separate hook instance (different assistantMessageId).
    // Expected: Stream B completes unaffected while Stream A remains paused.

    let releaseStreamASecondChunk = () => {};
    const streamASecondChunkReady = new Promise<void>((resolve) => {
      releaseStreamASecondChunk = resolve;
    });

    const streamA = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"A1"}}]}\n\n';
      await streamASecondChunkReady;
      yield 'data: {"choices":[{"delta":{"content":"A2"}}]}\n\n';
    })();
    const streamB = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"B1"}}]}\n\n';
      yield 'data: {"choices":[{"delta":{"content":"B2"}}]}\n\n';
    })();

    // A is set up first; B is set up after A has already paused (see below)
    vi.mocked(createChatStream).mockResolvedValueOnce(streamA).mockResolvedValueOnce(streamB);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "A1" }) // consumed by A
      .mockReturnValueOnce({ content: "A2" }) // consumed by A after resume
      .mockReturnValueOnce({ content: "B1" }) // consumed by B
      .mockReturnValueOnce({ content: "B2" }); // consumed by B

    const callbacksA = makeCallbacks();
    const callbacksB = makeCallbacks();

    const workflowsPauseOnFirst: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
        name: "pause on first chunk",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "stream-chunk-received",
            trigger: "trigger.chat.stream_chunk_received",
            when: { "==": [{ var: "event.stream.sequence" }, 1] },
            steps: [
              { type: "step.guard.max_runs", params: { max_runs: 2 } },
              { type: "step.control.pause_generation" },
            ],
          },
        ],
      },
    ];

    const { result: hookA } = renderHook(() => useChatStreaming(callbacksA));
    const { result: hookB } = renderHook(() => useChatStreaming(callbacksB));

    // Start A first; wait until it pauses on the first chunk
    const runA = hookA.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("concurrent-msg-A"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflowsPauseOnFirst,
    });

    await vi.waitFor(() => {
      expect(callbacksA.onContentUpdate).toHaveBeenCalledWith(buildMessageId("concurrent-msg-A"), "A1");
    });

    // A is now paused. Start B — it must not be affected by A's pause state.
    const runB = hookB.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("concurrent-msg-B"),
      requestSource: defaultRequestSource,
    });

    // Stream B should complete independently
    await runB;
    expect(callbacksB.onFinish).toHaveBeenCalledWith(buildMessageId("concurrent-msg-B"), expect.anything());

    // Stream A is still paused
    expect(callbacksA.onFinish).not.toHaveBeenCalled();

    // Resume A and let it finish
    releaseStreamASecondChunk();
    hookA.current.resume();
    await runA;

    expect(callbacksA.onFinish).toHaveBeenCalledWith(buildMessageId("concurrent-msg-A"), expect.anything());
  });

  it("cleanup of one stream does not deregister the controller of a concurrent stream", async () => {
    // Hook A finishes first; hook B is still active.
    // After A's cleanup, B's controller must still be registered and functional.

    let releaseBSecondChunk = () => {};
    const bSecondChunkReady = new Promise<void>((resolve) => {
      releaseBSecondChunk = resolve;
    });

    const streamA = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"A"}}]}\n\n';
    })();
    const streamB = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"B1"}}]}\n\n';
      await bSecondChunkReady;
      yield 'data: {"choices":[{"delta":{"content":"B2"}}]}\n\n';
    })();

    vi.mocked(createChatStream).mockResolvedValueOnce(streamA).mockResolvedValueOnce(streamB);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "A" })
      .mockReturnValueOnce({ content: "B1" })
      .mockReturnValueOnce({ content: "B2" });

    const callbacksA = makeCallbacks();
    const callbacksB = makeCallbacks();

    const { result: hookA } = renderHook(() => useChatStreaming(callbacksA));
    const { result: hookB } = renderHook(() => useChatStreaming(callbacksB));

    const runA = hookA.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-3", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("cleanup-msg-A"),
      requestSource: defaultRequestSource,
    });

    const runB = hookB.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-4", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("cleanup-msg-B"),
      requestSource: defaultRequestSource,
    });

    // Wait for A to finish (its cleanup deregisters buildMessageId("cleanup-msg-A"))
    await runA;
    expect(callbacksA.onFinish).toHaveBeenCalledWith(buildMessageId("cleanup-msg-A"), expect.anything());

    // B is still in progress — pause then resume to verify its controller is intact
    hookB.current.pause();
    releaseBSecondChunk();
    await Promise.resolve();
    await Promise.resolve();
    expect(callbacksB.onContentUpdate).not.toHaveBeenCalledWith(buildMessageId("cleanup-msg-B"), "B1B2");

    hookB.current.resume();
    await runB;
    expect(callbacksB.onFinish).toHaveBeenCalledWith(buildMessageId("cleanup-msg-B"), expect.anything());
  });
});

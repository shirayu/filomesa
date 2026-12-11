import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  chatCompletionsApiChatCompletionsPost: vi.fn(),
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

describe("useChatStreaming - stream_chunk_received workflows", () => {
  let mockCallbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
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

  it("pauses streaming when stream_chunk_received workflow executes pause_generation", async () => {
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

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("11111111-1111-4111-8111-111111111111"),
        name: "pause on chunk",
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

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    const run = result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-pause-by-workflow"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });

    await vi.waitFor(() => {
      expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-pause-by-workflow"), "A");
    });

    releaseSecondChunk();
    await Promise.resolve();
    await Promise.resolve();

    expect(mockCallbacks.onContentUpdate).not.toHaveBeenCalledWith(buildMessageId("assistant-pause-by-workflow"), "AB");

    result.current.resume();
    await run;

    expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-pause-by-workflow"), "AB");
  });

  it("calls onError and finalizes received content when stream_chunk_received workflow fails", async () => {
    const stream = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"A"}}]}\n\n';
      yield 'data: {"choices":[{"delta":{"content":"B"}}]}\n\n';
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "A" });

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("44444444-4444-4444-8444-444444444444"),
        name: "fail on first chunk",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "stream-chunk-received",
            trigger: "trigger.chat.stream_chunk_received",
            when: { "==": [{ var: "event.stream.sequence" }, 1] },
            steps: [{ type: "step.unsupported" }],
          },
        ],
      },
    ];

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-chunk-fail"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });

    expect(mockCallbacks.onError).toHaveBeenCalled();
    expect(mockCallbacks.onRemoveMessage).not.toHaveBeenCalled();
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-chunk-fail"),
      expect.objectContaining({ final_content: "A", final_reasoning: "" }),
    );
  });
});

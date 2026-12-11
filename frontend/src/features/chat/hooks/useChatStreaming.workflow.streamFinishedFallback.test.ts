import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createMockStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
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
const { chatCompletionsApiChatCompletionsPost } = await import("@/types/api/sdk.gen");
const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

describe("useChatStreaming - stream_finished workflow LLM step fallback", () => {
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

  it("calls onWorkflowDebug with fallback error trace when LLM step fails with fallback:continue", async () => {
    const onWorkflowDebug = vi.fn();
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"done"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "done" });
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockRejectedValue({
      status: 502,
      detail: "Bad Gateway",
      error_code: "error.externalApi.openaiError",
    });

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("cccccccc-cccc-4ccc-8ccc-cccccccccccc"),
        name: "llm with fallback",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "stream-finished",
            trigger: "trigger.chat.stream_finished",
            when: true,
            steps: [
              {
                id: "run-llm",
                type: "step.run.llm_task",
                params: {
                  model: "test-model",
                  prompt_template: "summarize: {{event.stream.content}}",
                  fallback: "continue",
                },
              },
            ],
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
        latestMessage: createTestMessage({ id: "req-builder-latest-6", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-llm-fallback"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
      onWorkflowDebug,
    });

    // Workflow completes (fallback:continue), so onError is NOT called
    expect(mockCallbacks.onError).not.toHaveBeenCalled();

    // But the debug log IS recorded with the fallback error trace
    expect(onWorkflowDebug).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: "workflow",
        trigger: "trigger.chat.stream_finished",
        selectedWorkflowIds: ["cccccccc-cccc-4ccc-8ccc-cccccccccccc"],
        trace: expect.arrayContaining([expect.objectContaining({ status: "error_continue" })]),
      }),
    );
  });

  it("calls onNotification when stream_finished LLM fallback stops the workflow", async () => {
    const onWorkflowDebug = vi.fn();
    const onNotification = vi.fn();
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"done"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "done" });
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockRejectedValue({
      status: 502,
      detail: "Bad Gateway",
      error_code: "error.externalApi.openaiError",
    });

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("dddddddd-dddd-4ddd-8ddd-dddddddddddd"),
        name: "llm with stop fallback",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "stream-finished",
            trigger: "trigger.chat.stream_finished",
            when: true,
            steps: [
              {
                id: "run-llm",
                type: "step.run.llm_task",
                params: {
                  model: "test-model",
                  prompt_template: "summarize: {{event.stream.content}}",
                  fallback: "stop_workflow",
                },
              },
              { id: "after-llm", type: "step.set.var", params: { name: "after", value: true } },
            ],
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
        latestMessage: createTestMessage({ id: "req-builder-latest-7", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-llm-fallback-stop"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
      onWorkflowDebug,
      onNotification,
    });

    expect(mockCallbacks.onError).not.toHaveBeenCalled();
    expect(onNotification).toHaveBeenCalledWith({
      level: "warning",
      messageKey: "chat.workflow.stoppedAfterStepFailed",
    });
    expect(onWorkflowDebug).toHaveBeenCalledWith(
      expect.objectContaining({
        trace: expect.arrayContaining([expect.objectContaining({ status: "error_stop_workflow" })]),
      }),
    );
  });
});

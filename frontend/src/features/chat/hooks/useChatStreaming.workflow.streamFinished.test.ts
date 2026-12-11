import { renderHook } from "@testing-library/react";
import type { MutableRefObject } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { StreamAutomationRuntime } from "@/features/chat/automation/streamRuntime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createMockStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";
import { finalizeStreamAutomationRuntime } from "./useChatStreaming.automation";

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

describe("useChatStreaming - stream_finished workflows", () => {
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

  it("executes stream_finished workflow after stream completes and calls the LLM task", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"done"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "done" });
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue({
      data: {
        choices: [{ message: { content: "post processed" } }],
        usage: { total_tokens: 12 },
      },
      error: undefined,
    });
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("22222222-2222-4222-8222-222222222222"),
        name: "finalize on stream finish",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "stream-finished",
            trigger: "trigger.chat.stream_finished",
            when: { "==": [{ var: "event.stream.status" }, "finished"] },
            steps: [
              {
                type: "step.run.llm_task",
                params: {
                  model: "gpt-4.1-mini",
                  prompt_template: "Finalize {{event.stream.content}}",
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
        latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-finished-workflow"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });
    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          model: "gpt-4.1-mini",
          messages: [expect.objectContaining({ role: "user", content: "Finalize done" })],
        }),
      }),
    );
  });

  it("passes partial accumulated content to stream_finished workflow when stream errors mid-way", async () => {
    const stream = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"partial"}}]}\n\n';
      throw new Error("stream broke");
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "partial" });
    vi.mocked(chatCompletionsApiChatCompletionsPost).mockResolvedValue({
      data: {
        choices: [{ message: { content: "handled" } }],
        usage: { total_tokens: 12 },
      },
      error: undefined,
    });

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("33333333-3333-4333-8333-333333333333"),
        name: "finalize on stream error",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "stream-finished",
            trigger: "trigger.chat.stream_finished",
            when: { "==": [{ var: "event.stream.status" }, "error"] },
            steps: [
              {
                type: "step.run.llm_task",
                params: {
                  model: "gpt-4.1-mini",
                  prompt_template: "Recover {{event.stream.content}}",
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
        latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-error-workflow"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });

    expect(chatCompletionsApiChatCompletionsPost).toHaveBeenCalledWith(
      expect.objectContaining({
        body: expect.objectContaining({
          messages: [expect.objectContaining({ role: "user", content: "Recover partial" })],
        }),
      }),
    );
  });

  it("calls onError (not throw) and skips onStreamFinished when stream_finished workflow fails", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"done"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "done" });

    const onStreamFinished = vi.fn();
    const callbacks = { ...mockCallbacks, onStreamFinished };

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("55555555-5555-4555-8555-555555555555"),
        name: "fail on stream finished",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "stream-finished",
            trigger: "trigger.chat.stream_finished",
            when: true,
            steps: [{ type: "step.unsupported" }],
          },
        ],
      },
    ];

    const { result } = renderHook(() => useChatStreaming(callbacks));

    const streamResult = await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-3", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-sfail"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });

    expect(streamResult).toEqual(
      expect.objectContaining({
        finalContent: "done",
        streamStatus: "error",
      }),
    );

    expect(callbacks.onError).toHaveBeenCalledTimes(1);
    expect(onStreamFinished).not.toHaveBeenCalled();
    expect(callbacks.setIsLoading).toHaveBeenLastCalledWith(false);
  });

  describe("finalizeStreamAutomationRuntime", () => {
    it("cleans up runtime and rethrows when dispatch fails", async () => {
      const cleanup = vi.fn();
      const runtimeRef: MutableRefObject<StreamAutomationRuntime | null> = {
        current: {
          awaitIdle: vi.fn().mockResolvedValue(undefined),
          dispatch: vi.fn().mockRejectedValue(new Error("stream finished failed")),
          cleanup,
          stop: vi.fn(),
        },
      };

      await expect(
        finalizeStreamAutomationRuntime(
          runtimeRef,
          {
            hasAutomationWorkflows: true,
            hasStreamChunkWorkflows: false,
            hasStreamFinishedWorkflows: true,
          },
          {
            selectedModel: trustedWireModelId("test-model"),
            chatParams: { temperature: 0.7 },
            chatPromptConfig: null,
            assistantMessageId: buildMessageId("assistant-finished-workflow"),
            regeneratingSourceMessageId: null,
            continuationSourceMessageId: null,
            finishReason: "stop",
          },
          {
            finalContent: "done",
            finalReasoning: "",
            streamStatus: "finished",
            streamErrorMessage: null,
            assistantMessagePayload: {
              id: buildMessageId("assistant-finished-workflow"),
              role: "assistant",
              text_content: "done",
              parts: [{ type: "text", text: "done" }],
            },
          },
        ),
      ).rejects.toThrow("stream finished failed");

      expect(cleanup).toHaveBeenCalledTimes(1);
      expect(runtimeRef.current).toBeNull();
    });
  });

  describe("onWorkflowDebug for stream_finished trigger", () => {
    it("calls onWorkflowDebug with selectedWorkflowIds and trace on success", async () => {
      const onWorkflowDebug = vi.fn();
      const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"hello"}}]}\n\n']);
      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "hello" });

      const workflows: WorkflowDefinition[] = [
        {
          schema_version: 4,
          id: buildWorkflowId("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"),
          name: "debug on stream finish",
          enabled: true,
          execution_priority: 100,
          on_error: "fail",
          events: [
            {
              id: "stream-finished",
              trigger: "trigger.chat.stream_finished",
              when: true,
              steps: [{ type: "step.set.var", params: { name: "x", value: "1" } }],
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
          latestMessage: createTestMessage({ id: "req-builder-latest-4", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-debug-success"),
        requestSource: defaultRequestSource,
        automationWorkflows: workflows,
        onWorkflowDebug,
      });

      expect(onWorkflowDebug).toHaveBeenCalledWith(
        expect.objectContaining({
          kind: "workflow",
          trigger: "trigger.chat.stream_finished",
          selectedWorkflowIds: ["aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"],
          trace: expect.arrayContaining([expect.objectContaining({ status: "applied" })]),
        }),
      );
    });

    it("calls onWorkflowDebug with trace when workflow fails (on_error: fail)", async () => {
      const onWorkflowDebug = vi.fn();
      const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"done"}}]}\n\n']);
      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "done" });

      const workflows: WorkflowDefinition[] = [
        {
          schema_version: 4,
          id: buildWorkflowId("bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"),
          name: "fail on stream finished",
          enabled: true,
          execution_priority: 100,
          on_error: "fail",
          events: [
            {
              id: "stream-finished",
              trigger: "trigger.chat.stream_finished",
              when: true,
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
          latestMessage: createTestMessage({ id: "req-builder-latest-5", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-debug-fail"),
        requestSource: defaultRequestSource,
        automationWorkflows: workflows,
        onWorkflowDebug,
      });

      expect(mockCallbacks.onError).toHaveBeenCalledTimes(1);
      expect(onWorkflowDebug).toHaveBeenCalledWith(
        expect.objectContaining({
          kind: "workflow",
          trigger: "trigger.chat.stream_finished",
          trace: expect.arrayContaining([expect.objectContaining({ status: "error_fail" })]),
        }),
      );
    });
  });
});

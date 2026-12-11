import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createMockStreamGenerator } from "@/features/chat/test-utils";
import { buildMessageId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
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

const buildLatestMessage = (text: string): Message => ({
  id: buildMessageId(`latest-${text}`),
  role: "user",
  parts: [{ type: "text", text }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: new Date().toISOString(),
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
});

const buildSystemMessage = (text: string): Message => ({
  id: buildMessageId(`system-${text}`),
  role: "system",
  parts: [{ type: "text", text }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: new Date().toISOString(),
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
});

describe("useChatStreaming - before_stream_start workflows", () => {
  const supportedCapabilities: ModelCapabilities = {
    image_input: "unknown",
    image_output: "unknown",
    audio_input: "unknown",
    audio_output: "unknown",
    reasoning: "supported",
  };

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

  it("applies workflow patch to chat_params and chat_prompt_config before sending stream request", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"patched"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "patched" });

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.patch"),
        name: "patch request params",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "before-stream-start",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.set.chat_params",
                params: { patch: { temperature: 0.2, top_p: 0.8 } },
              },
              {
                type: "step.set.chat_prompt_config",
                params: { patch: { history_message_count: 7 } },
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
      chatPromptConfig: null,
      requestMessages: [],
      requestBuilder: { historyMessages: [], latestMessage: buildLatestMessage("patch") },
      assistantMessageId: buildMessageId("assistant-patch"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });

    expect(createChatStream).toHaveBeenCalledWith(
      expect.objectContaining({ chatParams: { temperature: 0.2, top_p: 0.8 } }),
    );
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-patch"),
      expect.objectContaining({
        generation_request: expect.objectContaining({
          chat_params: { temperature: 0.2, top_p: 0.8 },
          chat_prompt_config: { history_message_count: 7 },
        }),
      }),
    );
  });

  it("keeps before-stream-start cooldown state across executions owned by the same hook", async () => {
    vi.useFakeTimers();
    vi.setSystemTime(0);
    vi.mocked(createChatStream).mockImplementation(async () =>
      createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"ok"}}]}\n\n']),
    );
    vi.mocked(processStreamChunk).mockReturnValue({ content: "ok" });

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("before-stream-start-cooldown-lifetime"),
        name: "before stream cooldown",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "before-stream-start",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              { type: "step.guard.cooldown", params: { cooldown_ms: 5000 } },
              { type: "step.set.chat_params", params: { patch: { temperature: 0.2 } } },
            ],
          },
        ],
      },
    ];

    try {
      const { result } = renderHook(() => useChatStreaming(mockCallbacks));
      const buildOptions = (assistantMessageId: string) => ({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: { historyMessages: [], latestMessage: buildLatestMessage("cooldown") },
        assistantMessageId: buildMessageId(assistantMessageId),
        requestSource: defaultRequestSource,
        automationWorkflows: workflows,
      });

      await result.current.executeStream(buildOptions("assistant-cooldown-1"));
      await result.current.executeStream(buildOptions("assistant-cooldown-2"));

      expect(createChatStream).toHaveBeenNthCalledWith(
        1,
        expect.objectContaining({ chatParams: { temperature: 0.2 } }),
      );
      expect(createChatStream).toHaveBeenNthCalledWith(
        2,
        expect.objectContaining({ chatParams: { temperature: 0.7 } }),
      );
    } finally {
      vi.useRealTimers();
    }
  });

  it("sends existing system history when loaded workflows are not selected", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"sent"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "sent" });
    const systemMessage = buildSystemMessage("imported system");
    const latestMessage = buildLatestMessage("hello");

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [systemMessage, latestMessage],
      requestBuilder: { historyMessages: [systemMessage], latestMessage },
      assistantMessageId: buildMessageId("assistant-system-history"),
      requestSource: defaultRequestSource,
      automationWorkflows: [
        {
          schema_version: 4,
          id: buildWorkflowId("disabled-system-history-workflow"),
          name: "disabled workflow",
          enabled: false,
          execution_priority: 100,
          on_error: "fail",
          events: [
            {
              id: "before-stream-start",
              trigger: "trigger.chat.before_stream_start",
              when: true,
              steps: [{ type: "step.set.chat_params", params: { patch: { temperature: 0.2 } } }],
            },
          ],
        },
      ],
    });

    expect(createChatStream).toHaveBeenCalledWith(
      expect.objectContaining({ messages: [systemMessage, latestMessage] }),
    );
  });

  it("does not call the provider when a workflow generates an unsupported system patch", async () => {
    const workflow: WorkflowDefinition = {
      schema_version: 4,
      id: buildWorkflowId("stream-invalid-system-patch"),
      name: "invalid system patch",
      enabled: true,
      execution_priority: 100,
      on_error: "fail",
      events: [
        {
          id: "before-stream-start",
          trigger: "trigger.chat.before_stream_start",
          when: true,
          steps: [
            {
              type: "step.set.request_context",
              params: {
                request_messages: [
                  { role: "system", text_content: "unsupported", parts: [{ type: "text", text: "unsupported" }] },
                ],
              },
            },
          ],
        },
      ],
    };

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [buildLatestMessage("hello")],
      requestBuilder: { historyMessages: [], latestMessage: buildLatestMessage("hello") },
      assistantMessageId: buildMessageId("assistant-invalid-system-patch"),
      requestSource: defaultRequestSource,
      automationWorkflows: [workflow],
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(mockCallbacks.onError).toHaveBeenCalled();
  });

  it("aborts sending and calls onError when before_stream_start workflow fails with on_error=fail", async () => {
    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.fail"),
        name: "fail workflow",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "before-stream-start",
            trigger: "trigger.chat.before_stream_start",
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
      requestBuilder: { historyMessages: [], latestMessage: buildLatestMessage("fail") },
      assistantMessageId: buildMessageId("assistant-fail"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(mockCallbacks.onError).toHaveBeenCalled();
    expect(mockCallbacks.onRemoveMessage).toHaveBeenCalledWith(buildMessageId("assistant-fail"));
  });

  it("removes workflow reasoning effort when the selected model does not support reasoning", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"gated"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "gated" });

    const workflows: WorkflowDefinition[] = [
      {
        schema_version: 4,
        id: buildWorkflowId("trigger.chat.before_stream_start.reasoning-gate"),
        name: "patch reasoning effort",
        enabled: true,
        execution_priority: 100,
        on_error: "fail",
        events: [
          {
            id: "before-stream-start",
            trigger: "trigger.chat.before_stream_start",
            when: true,
            steps: [
              {
                type: "step.set.chat_params",
                params: { patch: { reasoning_effort: "high" } },
              },
            ],
          },
        ],
      },
    ];

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { reasoning_effort: "low" },
      modelCapabilities: { ...supportedCapabilities, reasoning: "unknown" },
      requestMessages: [],
      requestBuilder: { historyMessages: [], latestMessage: buildLatestMessage("reasoning-gate") },
      assistantMessageId: buildMessageId("assistant-reasoning-gate"),
      requestSource: defaultRequestSource,
      automationWorkflows: workflows,
    });

    expect(createChatStream).toHaveBeenCalledWith(expect.objectContaining({ chatParams: {} }));
    expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
      buildMessageId("assistant-reasoning-gate"),
      expect.objectContaining({
        generation_request: expect.objectContaining({ chat_params: {} }),
      }),
    );
  });

  it("throws when regenerating and the stream request fails", async () => {
    vi.mocked(createChatStream).mockRejectedValue(new Error("Regeneration error"));

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await expect(
      result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: { historyMessages: [], latestMessage: buildLatestMessage("regen") },
        assistantMessageId: buildMessageId("assistant-7"),
        requestSource: defaultRequestSource,
        regeneratingSourceMessageId: buildMessageId("source-3"),
      }),
    ).rejects.toThrow();

    expect(mockCallbacks.onRemoveMessage).toHaveBeenCalledWith(buildMessageId("assistant-7"));
  });
});

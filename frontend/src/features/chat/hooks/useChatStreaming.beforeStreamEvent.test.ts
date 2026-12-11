import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: vi.fn((_error: unknown, fallback: string) => fallback),
  }),
}));

const { createChatStream, processStreamChunk } = await import("@/features/chat/streaming/chatStream");

describe("useChatStreaming before_stream_start payload", () => {
  let callbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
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

  it("should emit strict before_stream_start payload with all chat/request keys", async () => {
    const stream = (async function* () {
      yield 'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n';
    })();
    vi.mocked(createChatStream).mockResolvedValue(stream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "ok" });

    const { result } = renderHook(() => useChatStreaming(callbacks));
    const onBeforeStreamStartEvent = vi.fn();
    const requestMessages: Message[] = [
      {
        id: buildMessageId("m1"),
        role: "user",
        parts: [{ type: "text", text: "hello" }],
        session_id: null,
        user_id: null,
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        isStreaming: false,
      },
    ];

    await result.current.executeStream({
      selectedModel: trustedWireModelId("strict-model"),
      chatParams: {
        temperature: 0.4,
        max_completion_tokens: 128,
        max_tokens: null,
        top_p: 0.95,
        frequency_penalty: 0.2,
        presence_penalty: 0.1,
        n: 2,
        seed: 7,
        logit_bias: { "42": -3 },
        logprobs: true,
        top_logprobs: 2,
      },
      chatPromptConfig: {
        history_message_count: 5,
        manual_prompt_template: {
          before_system: "<sys>",
          after_system: "</sys>",
          before_user: "<usr>",
          after_user: "</usr>",
          before_assistant: "<asst>",
        },
      },
      requestMessages,
      requestBuilder: { historyMessages: [], latestMessage: requestMessages[0]! },
      assistantMessageId: buildMessageId("assistant-strict"),
      regeneratingSourceMessageId: buildMessageId("regen-1"),
      continuationSourceMessageId: buildMessageId("cont-1"),
      initialContent: "prefill",
      requestSource: {
        kind: "assistant_regenerate",
        messageId: buildMessageId("regen-1"),
        mode: null,
      },
      onBeforeStreamStartEvent,
    });

    expect(onBeforeStreamStartEvent).toHaveBeenCalledTimes(1);
    expect(onBeforeStreamStartEvent).toHaveBeenCalledWith({
      trigger: "trigger.chat.before_stream_start",
      event: {
        chat: {
          selected_model: "strict-model",
          conversation_model: "strict-model",
          chat_params: {
            temperature: 0.4,
            max_completion_tokens: 128,
            max_tokens: null,
            top_p: 0.95,
            frequency_penalty: 0.2,
            presence_penalty: 0.1,
            n: 2,
            seed: 7,
            logit_bias: { "42": -3 },
            logprobs: true,
            top_logprobs: 2,
          },
          chat_prompt_config: {
            history_message_count: 5,
            manual_prompt_template: {
              before_system: "<sys>",
              after_system: "</sys>",
              before_user: "<usr>",
              after_user: "</usr>",
              before_assistant: "<asst>",
            },
          },
        },
        request: {
          messages: [{ role: "user", text_content: "hello", parts: [{ type: "text", text: "hello" }] }],
          assistant_message_id: buildMessageId("assistant-strict"),
          regenerating_source_message_id: buildMessageId("regen-1"),
          continuation_source_message_id: buildMessageId("cont-1"),
          has_initial_content: true,
          source: {
            kind: "assistant_regenerate",
            message_id: buildMessageId("regen-1"),
            mode: null,
          },
        },
      },
    });
  });
});

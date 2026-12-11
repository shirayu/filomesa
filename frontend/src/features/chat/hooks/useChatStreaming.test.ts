import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { createMockStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
import {
  buildMessageId,
  buildSessionId,
  buildTokenCount,
  buildUserId,
  buildWorkflowId,
} from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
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

describe("useChatStreaming", () => {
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

  describe("executeStream", () => {
    it("should execute stream successfully", async () => {
      const mockStream = createMockStreamGenerator([
        'data: {"choices":[{"delta":{"content":"Hello"}}]}\n\n',
        'data: {"choices":[{"delta":{"content":" World"}}]}\n\n',
      ]);

      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk)
        .mockReturnValueOnce({ content: "Hello" })
        .mockReturnValueOnce({ content: " World" });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));

      const testMessages: Message[] = [
        {
          id: buildMessageId("msg-1"),
          role: "user",
          parts: [{ type: "text", text: "Test" }],
          session_id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          parent_chat_message_id: null,
          created_at: "2024-01-01T00:00:00Z",
          isStreaming: false,
        },
      ];

      const onBeforeStreamStartEvent = vi.fn();

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: testMessages,
        requestBuilder: { historyMessages: [], latestMessage: testMessages[0]! },
        assistantMessageId: buildMessageId("assistant-1"),
        requestSource: defaultRequestSource,
        onBeforeStreamStartEvent,
      });

      expect(mockCallbacks.setIsLoading).toHaveBeenCalledWith(true);
      expect(mockCallbacks.setStreamingMessageId).toHaveBeenCalledWith(buildMessageId("assistant-1"));
      expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "Hello");
      expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-1"), "Hello World");
      expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
        buildMessageId("assistant-1"),
        expect.objectContaining({
          generation_request: expect.objectContaining({
            model: "test-model",
            chat_params: { temperature: 0.7 },
          }),
        }),
      );
      expect(onBeforeStreamStartEvent).toHaveBeenCalledWith({
        trigger: "trigger.chat.before_stream_start",
        event: {
          chat: {
            selected_model: "test-model",
            conversation_model: "test-model",
            chat_params: { temperature: 0.7 },
            chat_prompt_config: null,
          },
          request: {
            messages: [{ role: "user", text_content: "Test", parts: [{ type: "text", text: "Test" }] }],
            assistant_message_id: buildMessageId("assistant-1"),
            regenerating_source_message_id: null,
            continuation_source_message_id: null,
            has_initial_content: false,
            source: {
              kind: "chat_input",
              message_id: null,
              mode: null,
            },
          },
        },
      });
      expect(mockCallbacks.setIsLoading).toHaveBeenCalledWith(false);
      expect(mockCallbacks.setStreamingMessageId).toHaveBeenCalledWith(null);
    });

    it("should send automation-appended request message to createChatStream", async () => {
      const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"ok"}}]}\n\n']);
      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "ok" });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));
      const testMessages: Message[] = [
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
      ];
      const automationWorkflows: WorkflowDefinition[] = [
        {
          schema_version: 4,
          id: buildWorkflowId("wf-append-request"),
          name: "append request",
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
                  type: "step.append.request_message",
                  params: {
                    role: "user",
                    content_template: "policy",
                  },
                },
              ],
            },
          ],
        },
      ];

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: testMessages,
        requestBuilder: { historyMessages: [], latestMessage: testMessages[0]! },
        assistantMessageId: buildMessageId("assistant-automation"),
        requestSource: defaultRequestSource,
        automationWorkflows,
      });

      expect(createChatStream).toHaveBeenCalledWith(
        expect.objectContaining({
          messages: [
            expect.objectContaining({ role: "user", parts: [{ type: "text", text: "hello" }] }),
            expect.objectContaining({ role: "user", text_content: "policy" }),
          ],
        }),
      );
    });

    it("should handle regeneration state", async () => {
      const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"Regenerated"}}]}\n\n']);

      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "Regenerated" });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-2"),
        requestSource: defaultRequestSource,
        regeneratingSourceMessageId: buildMessageId("source-1"),
      });

      expect(mockCallbacks.setRegeneratingMessageId).toHaveBeenCalledWith(buildMessageId("source-1"));
      expect(mockCallbacks.setMessageOperationState).toHaveBeenCalledWith({
        type: "regenerating",
        messageId: buildMessageId("source-1"),
      });
    });

    it("should handle continuation state", async () => {
      const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"Continued"}}]}\n\n']);

      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "Continued" });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-3"),
        requestSource: defaultRequestSource,
        continuationSourceMessageId: buildMessageId("source-2"),
      });

      expect(mockCallbacks.setMessageOperationState).toHaveBeenCalledWith({
        type: "continuing",
        messageId: buildMessageId("source-2"),
      });
    });

    it("should handle initial content", async () => {
      const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":" more"}}]}\n\n']);

      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk).mockReturnValueOnce({ content: " more" });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-3", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-4"),
        requestSource: defaultRequestSource,
        initialContent: "Initial",
      });

      expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-4"), "Initial more");
    });

    it("should accumulate generation records", async () => {
      const mockStream = createMockStreamGenerator([
        'data: {"choices":[{"delta":{"content":"Test"}}]}\n\n',
        'data: {"choices":[{"delta":{"content":" content"}}]}\n\n',
      ]);

      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk)
        .mockReturnValueOnce({
          content: "Test",
          generation_result: { token_usage: { prompt_tokens: buildTokenCount(10) } },
        })
        .mockReturnValueOnce({
          content: " content",
          generation_result: { token_usage: { completion_tokens: buildTokenCount(5) } },
        });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-7", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-5"),
        requestSource: defaultRequestSource,
      });

      expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
        buildMessageId("assistant-5"),
        expect.objectContaining({
          generation_request: expect.objectContaining({
            model: "test-model",
            chat_params: { temperature: 0.7 },
          }),
          generation_result: expect.objectContaining({
            token_usage: expect.objectContaining({ completion_tokens: 5 }),
          }),
        }),
      );
    });

    it("should store reasoning text in metadata without updating visible content", async () => {
      const mockStream = createMockStreamGenerator([
        'data: {"choices":[{"delta":{"reasoning_content":"Step 1"}}]}\n\n',
        'data: {"choices":[{"delta":{"reasoning_content":" and Step 2"}}]}\n\n',
      ]);

      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk)
        .mockReturnValueOnce({ content: null, reasoningContent: "Step 1" })
        .mockReturnValueOnce({ content: null, reasoningContent: " and Step 2" });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-8", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-reasoning-only"),
        requestSource: defaultRequestSource,
      });

      expect(mockCallbacks.onContentUpdate).not.toHaveBeenCalled();
      expect(mockCallbacks.onReasoningUpdate).toHaveBeenCalledWith(
        buildMessageId("assistant-reasoning-only"),
        "Step 1",
      );
      expect(mockCallbacks.onReasoningUpdate).toHaveBeenCalledWith(
        buildMessageId("assistant-reasoning-only"),
        "Step 1 and Step 2",
      );
      expect(mockCallbacks.onFinish).toHaveBeenCalledWith(
        buildMessageId("assistant-reasoning-only"),
        expect.any(Object),
      );
    });

    it("should prioritize content updates and store reasoning separately", async () => {
      const mockStream = createMockStreamGenerator([
        'data: {"choices":[{"delta":{"content":"Answer","reasoning_content":"Plan"}}]}\n\n',
      ]);

      vi.mocked(createChatStream).mockResolvedValue(mockStream);
      vi.mocked(processStreamChunk).mockReturnValueOnce({
        content: "Answer",
        reasoningContent: "Plan",
      });

      const { result } = renderHook(() => useChatStreaming(mockCallbacks));

      await result.current.executeStream({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.7 },
        requestMessages: [],
        requestBuilder: {
          historyMessages: [],
          latestMessage: createTestMessage({ id: "req-builder-latest-9", role: "user", text: "test" }),
        },
        assistantMessageId: buildMessageId("assistant-mixed"),
        requestSource: defaultRequestSource,
      });

      expect(mockCallbacks.onContentUpdate).toHaveBeenCalledWith(buildMessageId("assistant-mixed"), "Answer");
      expect(mockCallbacks.onReasoningUpdate).toHaveBeenCalledWith(buildMessageId("assistant-mixed"), "Plan");
      expect(mockCallbacks.onFinish).toHaveBeenCalledWith(buildMessageId("assistant-mixed"), expect.any(Object));
    });
  });
});

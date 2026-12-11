import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { hasMatchingLocalAction, resetLocalActionLedgerForTests } from "@/features/chat/sessions/chatLocalActionLedger";
import { createMockStreamGenerator } from "@/features/chat/test-utils";
import {
  buildActionId,
  buildMessageId,
  buildRequestCorrelationId,
  buildSessionId,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
import { type StreamingCallbacks, useChatStreaming } from "./useChatStreaming";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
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

const sessionId = buildSessionId("session-ledger-wiring-1");

describe("useChatStreaming <-> local action ledger production wiring", () => {
  let mockCallbacks: StreamingCallbacks;

  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    resetLocalActionLedgerForTests();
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

  it("registers the durable control frame's action ID into the tab-local ledger for the streaming session", async () => {
    const actionId = buildActionId("action-wiring-1");
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"Hi"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: null,
      control_frame: {
        action_id: actionId,
        request_correlation_id: buildRequestCorrelationId("corr-1"),
        assistant_message_id: buildMessageId("assistant-1"),
        action_kind: DURABLE_ACTION_KIND.REGENERATE,
      },
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    const testMessages: Message[] = [
      {
        id: buildMessageId("msg-1"),
        role: "user",
        parts: [{ type: "text", text: "Test" }],
        session_id: sessionId,
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        isStreaming: false,
      },
    ];

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.REGENERATE })).toBe(false);

    await result.current.executeStream({
      sessionId,
      selectedModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: testMessages,
      requestBuilder: { historyMessages: [], latestMessage: testMessages[0]! },
      assistantMessageId: buildMessageId("assistant-1"),
      requestSource: defaultRequestSource,
    });

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.REGENERATE })).toBe(true);
  });

  it("clears the admitted action when discard-partial abort definitively drops the stream", async () => {
    const actionId = buildActionId("action-wiring-discard");
    let resolveControlFrame!: () => void;
    const controlFrameProcessed = new Promise<void>((resolve) => {
      resolveControlFrame = resolve;
    });
    let capturedAbortSignal: AbortSignal | null = null;
    const mockStream = (async function* () {
      yield {};
      await new Promise<never>((_, reject) => {
        capturedAbortSignal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")));
      });
    })();
    vi.mocked(createChatStream).mockImplementation(({ abortSignal }: { abortSignal: AbortSignal }) => {
      capturedAbortSignal = abortSignal;
      return Promise.resolve(mockStream);
    });
    vi.mocked(processStreamChunk).mockImplementationOnce(() => {
      resolveControlFrame();
      return {
        content: null,
        control_frame: {
          action_id: actionId,
          request_correlation_id: buildRequestCorrelationId("corr-discard"),
          assistant_message_id: buildMessageId("assistant-discard"),
          action_kind: DURABLE_ACTION_KIND.SEND,
        },
      };
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    const testMessages: Message[] = [
      {
        id: buildMessageId("msg-discard"),
        role: "user",
        parts: [{ type: "text", text: "Test" }],
        session_id: sessionId,
        user_id: buildUserId("user-discard"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        isStreaming: false,
      },
    ];
    const streamPromise = result.current.executeStream({
      sessionId,
      selectedModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: testMessages,
      requestBuilder: { historyMessages: [], latestMessage: testMessages[0]! },
      assistantMessageId: buildMessageId("assistant-discard"),
      requestSource: defaultRequestSource,
      abortPolicy: "discard-partial",
    });

    await controlFrameProcessed;
    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
    result.current.abort();
    await streamPromise;

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });

  it("does not register a ledger entry when the stream has no sessionId (temp/unsaved chat)", async () => {
    const actionId = buildActionId("action-wiring-2");
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"Hi"}}]}\n\n']);
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({
      content: null,
      control_frame: {
        action_id: actionId,
        request_correlation_id: buildRequestCorrelationId("corr-2"),
        assistant_message_id: buildMessageId("assistant-2"),
        action_kind: DURABLE_ACTION_KIND.SEND,
      },
    });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));
    const testMessages: Message[] = [
      {
        id: buildMessageId("msg-2"),
        role: "user",
        parts: [{ type: "text", text: "Test" }],
        session_id: sessionId,
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        isStreaming: false,
      },
    ];

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: testMessages,
      requestBuilder: { historyMessages: [], latestMessage: testMessages[0]! },
      assistantMessageId: buildMessageId("assistant-2"),
      requestSource: defaultRequestSource,
    });

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });
});

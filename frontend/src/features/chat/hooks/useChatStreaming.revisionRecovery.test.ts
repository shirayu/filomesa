import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import { createMockStreamGenerator, createTestMessage } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId, buildSessionRevision, buildUserId } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId } from "@/types/semantic-types.gen";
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
    getChatHistory: vi.fn(),
    getChatSessionMetadata: vi.fn(),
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
const { chatSessionService } = await import("@/features/chat/sessions/chatSessionService");

const defaultRequestSource = { kind: "chat_input", messageId: null, mode: null } as const;

describe("useChatStreaming revision recovery", () => {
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

  it("recovers unknown session revision before starting a persisted stream", async () => {
    const mockStream = createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"Recovered"}}]}\n\n']);

    vi.mocked(chatSessionService.getChatSessionMetadata).mockResolvedValueOnce({
      id: buildSessionId("metadata-session"),
      user_id: buildUserId("metadata-user"),
      title: null,
      created_at: "2024-01-01T00:00:00Z",
      last_activity: "2024-01-01T00:00:00Z",
      revision: buildSessionRevision(7),
    });
    vi.mocked(createChatStream).mockResolvedValue(mockStream);
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "Recovered" });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: { temperature: 0.7 },
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-1", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-recovered-revision"),
      requestSource: defaultRequestSource,
      sessionId: buildSessionId("session-1"),
    });

    expect(chatSessionService.getChatSessionMetadata).toHaveBeenCalledWith(buildSessionId("session-1"));
    expect(chatSessionService.getChatHistory).not.toHaveBeenCalled();
    expect(createChatStream).toHaveBeenCalledWith(
      expect.objectContaining({
        sessionId: buildSessionId("session-1"),
        expectedRevision: 7,
      }),
    );
  });

  it("adopts the revision a persisted provider failure reported before its error frame", async () => {
    vi.mocked(chatSessionService.getChatSessionMetadata).mockResolvedValueOnce({
      id: buildSessionId("session-1"),
      user_id: buildUserId("metadata-user"),
      title: null,
      created_at: "2024-01-01T00:00:00Z",
      last_activity: "2024-01-01T00:00:00Z",
      revision: buildSessionRevision(7),
    });
    vi.mocked(createChatStream).mockResolvedValue(
      (async function* () {
        yield* createMockStreamGenerator(["metadata"]);
        throw new StreamingError({ message: "Provider failed" });
      })(),
    );
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: "", session_revision: buildSessionRevision(8) });

    const { result } = renderHook(() => useChatStreaming(mockCallbacks));

    const finalState = await result.current.executeStream({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: {},
      requestMessages: [],
      requestBuilder: {
        historyMessages: [],
        latestMessage: createTestMessage({ id: "req-builder-latest-2", role: "user", text: "test" }),
      },
      assistantMessageId: buildMessageId("assistant-provider-failure"),
      requestSource: defaultRequestSource,
      sessionId: buildSessionId("session-1"),
    });

    expect(finalState?.streamStatus).toBe("error");
    expect(getExpectedSessionRevision(buildSessionId("session-1"))).toBe(8);
  });
});

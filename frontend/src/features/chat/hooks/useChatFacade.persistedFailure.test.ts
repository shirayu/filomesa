import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMockStreamGenerator, createProviderStreamingError } from "@/features/chat/test-utils";
import { buildErrorId, buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { GENERATION_FAILURE_SOURCE } from "@/types/api/contracts.gen";
import { trustedSessionRevision, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
import { buildCreateChatSessionRequest } from "../sessions/savePayload";
import { useChatFacade } from "./useChatFacade";
import type { StreamingGenerationData } from "./useChatStreaming";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatHistoryReconciliationTrigger", () => ({
  triggerChatHistoryReconciliation: vi.fn().mockResolvedValue(undefined),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

const { createChatStream, processStreamChunk } = await import("@/features/chat/streaming/chatStream");
const { triggerChatHistoryReconciliation } = await import("@/features/chat/sessions/chatHistoryReconciliationTrigger");

const sessionId = buildSessionId("session-1");
const failedId = buildMessageId("failed-assistant");

const savedFailure = (text: string): StreamingGenerationData => ({
  persisted_message: { id: failedId, parent_chat_message_id: buildMessageId("user-1") },
  persisted_chat_message: {
    id: failedId,
    role: "assistant",
    parts: [{ type: "text", text }],
    session_id: sessionId,
    user_id: buildUserId("user-1"),
    parent_chat_message_id: buildMessageId("user-1"),
    continuation_source_message_id: null,
    deleted_source_message_id: null,
    edited_source_message_id: null,
    created_at: "2024-01-01T00:00:00Z",
    generation_request: null,
    generation_result: { failure: { source: GENERATION_FAILURE_SOURCE.SERVER_OBSERVED } },
    generation_telemetry: null,
  },
  session_revision: trustedSessionRevision(2),
});

const failingStream = async function* (chunks: string[]) {
  yield* createMockStreamGenerator(chunks);
  throw createProviderStreamingError();
};

const renderFacade = () =>
  renderHook(() =>
    useChatFacade({
      selectedModel: trustedWireModelId("test-model"),
      chatParams: {},
      chatPromptConfig: null,
      currentSessionId: sessionId,
      onSessionGone: vi.fn(),
      queryClient: new QueryClient(),
    }),
  );

describe("useChatFacade persisted provider failure", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(processStreamChunk).mockReset();
    resetChatSaveCoordinatorForTest();
  });

  it.each([
    { name: "partial output", text: "partial answer" },
    { name: "no output", text: "" },
  ])("keeps the saved failed answer with $name visible and converges to history", async ({ text }) => {
    vi.mocked(createChatStream).mockResolvedValue(failingStream(["content", "metadata"]));
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: text })
      .mockReturnValueOnce({ content: "", ...savedFailure(text) });
    const { result } = renderFacade();

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    const failed = result.current.chatTree.nodeMap.get(failedId)?.message;
    expect(failed?.parts).toEqual([{ type: "text", text }]);
    expect(failed?.generation_result?.failure).toEqual({ source: "server_observed" });
    expect(failed?.localPartialFailure).toBeUndefined();
    expect(result.current.messages.at(-1)?.id).toBe(failedId);
    expect(result.current.isLoading).toBe(false);
    expect(result.current.error).not.toBeNull();
    expect(triggerChatHistoryReconciliation).toHaveBeenCalledTimes(1);
  });

  it("removes the optimistic answer when an empty failure was not saved", async () => {
    vi.mocked(createChatStream).mockResolvedValue(failingStream([]));
    const { result } = renderFacade();

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    expect(createChatStream).toHaveBeenCalledTimes(1);
    expect(result.current.messages.map((message) => message.role)).toEqual(["user"]);
    expect(triggerChatHistoryReconciliation).not.toHaveBeenCalled();
  });
});

describe("useChatFacade failure before a session exists", () => {
  const errorId = buildErrorId("occurrence");

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(processStreamChunk).mockReset();
    resetChatSaveCoordinatorForTest();
  });

  const renderSessionless = () =>
    renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("test-model"),
        chatParams: { temperature: 0.25, response_format: { type: "json_object" } },
        chatPromptConfig: null,
        currentSessionId: undefined,
        onSessionGone: vi.fn(),
        queryClient: new QueryClient(),
      }),
    );

  it.each(["partial answer", ""])("records the failure on the answer %j so the first save carries it", async (text) => {
    vi.mocked(createChatStream).mockResolvedValue(
      (async function* () {
        yield* createMockStreamGenerator(["content"]);
        throw createProviderStreamingError({
          error_id: errorId,
          detail: "raw provider text",
          context: { phase: "provider_eof", chunk_count: 0 },
        });
      })(),
    );
    vi.mocked(processStreamChunk).mockReturnValueOnce({ content: text });
    const { result } = renderSessionless();
    const versionBefore = result.current.generationFinalizedVersion;

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    expect(result.current.generationFinalizedVersion).toBeGreaterThan(versionBefore);
    const saved = buildCreateChatSessionRequest(result.current.allMessages).messages;
    expect(saved.map((message) => message.role)).toEqual(["user", "assistant"]);
    expect(saved[1]?.parts).toMatchObject([{ type: "text", text }]);
    expect(saved[1]?.generation_result?.failure).toEqual({
      source: "client_reported",
      error_id: errorId,
      error_code: "error.externalApi.openaiStreamInterrupted",
      phase: "provider_eof",
    });
  });

  it("records the request but no diagnosis for a failure without a server error frame", async () => {
    vi.mocked(createChatStream).mockResolvedValue(
      // biome-ignore lint/correctness/useYield: the connection drops before any chunk
      (async function* () {
        throw new TypeError("network lost");
      })(),
    );
    const { result } = renderSessionless();

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    const saved = buildCreateChatSessionRequest(result.current.allMessages).messages.at(-1);
    expect(saved?.generation_result?.failure).toEqual({ source: "client_reported" });
    expect(saved?.generation_request).toMatchObject({
      model: "test-model",
      chat_params: { temperature: 0.25, response_format: { type: "json_object" } },
    });
  });

  it("does not record a request that was rejected before streaming", async () => {
    vi.mocked(createChatStream).mockRejectedValue(new Error("rejected"));
    const { result } = renderSessionless();

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    expect(createChatStream).toHaveBeenCalledTimes(1);
    expect(result.current.allMessages.map((message) => message.role)).toEqual(["user"]);
  });
});

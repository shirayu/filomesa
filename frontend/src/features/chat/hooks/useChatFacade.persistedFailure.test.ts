import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { StreamingError } from "@/features/chat/streaming/chatStream.errors";
import { createMockStreamGenerator } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { GENERATION_FAILURE_SOURCE } from "@/types/api/contracts.gen";
import { trustedSessionRevision, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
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
  throw new StreamingError({ message: "Provider failed" });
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

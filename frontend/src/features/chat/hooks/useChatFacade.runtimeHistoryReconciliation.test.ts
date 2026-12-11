import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMockStreamGenerator } from "@/features/chat/test-utils";
import { buildActionId, buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { ChatParams } from "@/types/chat";
import { trustedSessionRevision, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest } from "../sessions/chatSaveCoordinator";
import { shouldTriggerStreamTerminalReconciliation } from "./streamTerminalReconciliationPolicy";
import { useChatFacade } from "./useChatFacade";
import type { StreamingGenerationData } from "./useChatStreaming";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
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

const persistedTerminalData = (
  sessionId = "session-1",
  messageKey = "persisted-assistant",
): StreamingGenerationData => ({
  persisted_message: {
    id: buildMessageId(messageKey),
    parent_chat_message_id: buildMessageId("user-1"),
    continuation_source_message_id: null,
    deleted_source_message_id: null,
  },
  persisted_chat_message: {
    id: buildMessageId(messageKey),
    role: "assistant",
    parts: [{ type: "text", text: "canonical answer" }],
    session_id: buildSessionId(sessionId),
    user_id: buildUserId("user-1"),
    parent_chat_message_id: buildMessageId("user-1"),
    continuation_source_message_id: null,
    deleted_source_message_id: null,
    edited_source_message_id: null,
    created_at: "2024-01-01T00:00:00Z",
    generation_request: null,
    generation_result: null,
    generation_telemetry: null,
  },
  session_revision: trustedSessionRevision(2),
});

describe("useChatFacade runtime-history terminal reconciliation", () => {
  const chatParams: ChatParams = {
    temperature: 0.7,
    max_tokens: 100,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it.each([
    {
      name: "successful persisted terminal",
      data: persistedTerminalData(),
      currentSessionId: buildSessionId("session-1"),
      expected: true,
    },
    {
      name: "missing persisted proof",
      data: { final_content: "local answer" } satisfies StreamingGenerationData,
      currentSessionId: buildSessionId("session-1"),
      expected: false,
    },
    {
      name: "same-session error partial with admitted action identity",
      data: {
        final_content: "retained answer",
        local_partial_failure: {
          session_id: buildSessionId("session-1"),
          action_id: buildActionId("failed-stream-action"),
        },
      } satisfies StreamingGenerationData,
      currentSessionId: buildSessionId("session-1"),
      expected: true,
    },
    {
      name: "missing persisted chat message",
      data: {
        persisted_message: persistedTerminalData().persisted_message,
        final_content: "local answer",
      } satisfies StreamingGenerationData,
      currentSessionId: buildSessionId("session-1"),
      expected: false,
    },
    {
      name: "mismatched session",
      data: persistedTerminalData("other-session"),
      currentSessionId: buildSessionId("session-1"),
      expected: false,
    },
    {
      name: "aborted partial",
      data: {
        ...persistedTerminalData(),
        generation_result: { finish_reason: "aborted" },
      } satisfies StreamingGenerationData,
      currentSessionId: buildSessionId("session-1"),
      expected: false,
    },
    {
      name: "no current session",
      data: persistedTerminalData(),
      currentSessionId: undefined,
      expected: false,
    },
  ])("gates mutation-completion trigger for $name", ({ data, currentSessionId, expected }) => {
    expect(shouldTriggerStreamTerminalReconciliation(data, currentSessionId)).toBe(expected);
  });

  it("triggers same-tab runtime-history settled apply after a persisted stream terminal: same-tab-terminal-selection-continuity", async () => {
    const queryClient = new QueryClient();
    const sessionId = buildSessionId("session-1");
    vi.mocked(createChatStream).mockResolvedValue(
      createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"answer"}}]}\n\n']),
    );
    vi.mocked(processStreamChunk).mockReturnValue({
      content: "answer",
      ...persistedTerminalData(sessionId),
    });

    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("test-model"),
        chatParams,
        chatPromptConfig: null,
        currentSessionId: sessionId,
        onSessionGone: vi.fn(),
        queryClient,
      }),
    );

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    expect(triggerChatHistoryReconciliation).toHaveBeenCalledWith(queryClient, sessionId, "mutation-completion");
  });

  it("applies the persisted assistant before the next send admission", async () => {
    const queryClient = new QueryClient();
    const sessionId = buildSessionId("session-1");
    vi.mocked(createChatStream).mockImplementation(async () =>
      createMockStreamGenerator(['data: {"choices":[{"delta":{"content":"answer"}}]}\n\n']),
    );
    let streamCount = 0;
    vi.mocked(processStreamChunk).mockImplementation(() => {
      const messageKey = streamCount++ === 0 ? "persisted-assistant" : "persisted-assistant-follow-up";
      return {
        content: "answer",
        ...persistedTerminalData(sessionId, messageKey),
      };
    });

    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("test-model"),
        chatParams,
        chatPromptConfig: null,
        currentSessionId: sessionId,
        onSessionGone: vi.fn(),
        queryClient,
      }),
    );

    await act(async () => {
      await result.current.sendMessage("hello");
    });

    expect(result.current.chatTree.nodeMap.get(buildMessageId("persisted-assistant"))?.message).toMatchObject({
      id: buildMessageId("persisted-assistant"),
      session_id: sessionId,
    });

    let nextSendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      nextSendResult = await result.current.sendMessage("follow up");
    });

    expect(nextSendResult).toMatchObject({ admission: "admitted" });
    expect(nextSendResult).not.toEqual({ admission: "blocked-before-admission", reason: "invalid-message" });
    expect(createChatStream).toHaveBeenCalledTimes(2);
  });
});

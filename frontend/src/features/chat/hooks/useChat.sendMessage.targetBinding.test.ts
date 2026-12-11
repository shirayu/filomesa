import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";
import { buildStreamPersistedStepEvidence } from "@/features/chat/test-utils";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import {
  parseMessageId,
  trustedSessionRevision,
  trustedTokenCount,
  trustedWireModelId,
} from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

const uuidMock = vi.hoisted(() => ({ counter: 0 }));

vi.mock("uuid", async (importOriginal) => {
  const actual = await importOriginal<typeof import("uuid")>();
  return {
    ...actual,
    v7: () => {
      uuidMock.counter += 1;
      return `00000000-0000-7000-8000-${uuidMock.counter.toString().padStart(12, "0")}`;
    },
  };
});

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
    saveSession: vi.fn(),
  },
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (error: unknown, defaultMessage: string) => ({
    source: "client" as const,
    message: error instanceof Error ? error.message : typeof error === "string" ? error : defaultMessage,
    retryable: false,
  }),
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (error: unknown, defaultMessage: string): string =>
      error instanceof Error ? error.message : typeof error === "string" ? error : defaultMessage,
    extractErrorMessage: (error: unknown, defaultMessage: string): string =>
      error instanceof Error ? error.message : typeof error === "string" ? error : defaultMessage,
  }),
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("useChatFacade sendMessage target binding", () => {
  beforeEach(() => {
    uuidMock.counter = 0;
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
  });

  it("saves existing-session send only when stream metadata targets the reserved messages", async () => {
    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("gpt-3.5-turbo"),
        chatParams: { temperature: 0.7, max_tokens: 100 },
        chatPromptConfig: null,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
        onSessionGone: vi.fn(),
        queryClient: new QueryClient(),
      }),
    );
    vi.mocked(createChatStream).mockResolvedValue(
      (async function* () {
        yield { choices: [{ delta: { content: "Hello" } }] };
        yield { choices: [{ delta: {} }] };
      })(),
    );
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Hello" })
      .mockReturnValueOnce({
        content: null,
        session_revision: trustedSessionRevision(2),
        evidence_by_step: {
          [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
            step: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
            sessionId: buildSessionId("session-1"),
            sessionRevision: trustedSessionRevision(2),
            messageId: parseMessageId("00000000-0000-7000-8000-000000000001"),
          }),
          [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
            step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
            sessionId: buildSessionId("session-1"),
            sessionRevision: trustedSessionRevision(2),
            messageId: parseMessageId("00000000-0000-7000-8000-000000000002"),
          }),
        },
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      });

    let sendResult: Awaited<ReturnType<typeof result.current.sendMessage>> | undefined;
    await act(async () => {
      sendResult = await result.current.sendMessage("Test message");
    });

    expect(sendResult).toMatchObject({
      status: "saved",
      actionKind: "send-message",
      evidenceByStep: {
        [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: {
          messageId: "00000000-0000-7000-8000-000000000001",
        },
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: {
          messageId: "00000000-0000-7000-8000-000000000002",
        },
      },
    });
  });
});

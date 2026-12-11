import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  normalizeError: (_error: unknown, defaultMessage: string) => ({
    message: defaultMessage,
    retryable: false,
    source: "client",
  }),
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) {
        return error.message;
      }
      if (typeof error === "string") {
        return error;
      }
      return defaultMessage;
    },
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
    saveSession: vi.fn(),
  },
}));

import {
  createAssistantContinuationStream,
  createChatStream,
  processStreamChunk,
} from "@/features/chat/streaming/chatStream";
import {
  PERSISTED_MUTATION_CALLER_KIND,
  PERSISTED_MUTATION_CONFLICT_POLICY,
  PERSISTED_MUTATION_ID,
  PERSISTED_MUTATION_REVISION_BATON_SOURCE,
  PERSISTED_MUTATION_STEP_KIND,
  PERSISTED_MUTATION_STREAM_KIND,
} from "@/types/api/contracts.gen";
import { trustedSessionRevision, trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";

describe("useChatFacade - continuation persistence metadata", () => {
  const queryClient = new QueryClient();
  const defaultProps = {
    selectedModel: trustedWireModelId("gpt-3.5-turbo"),
    chatParams: {
      temperature: 0.7,
      max_tokens: 100,
    } satisfies ChatParams,
    chatPromptConfig: null,
    onSessionGone: vi.fn(),
    queryClient,
    currentSessionId: buildSessionId("session-1"),
  };

  const buildMessage = (overrides: Partial<Message> & { text: string }): Message => ({
    id: overrides.id ?? buildMessageId("message-1"),
    role: overrides.role ?? "user",
    parts: [{ type: "text", text: overrides.text }],
    session_id: buildSessionId("session-1"),
    user_id: null,
    parent_chat_message_id: null,
    created_at: new Date().toISOString(),
    isStreaming: false,
    ...overrides,
  });

  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("returns saved continuation evidence from persisted stream metadata: assistant-edit-continue-terminal-settled-apply", async () => {
    const { result } = renderHook(() => useChatFacade(defaultProps));
    const userMessage = buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      text: "Question",
      parent_chat_message_id: null,
    });
    const assistantMessage = buildMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      text: "Partial answer",
      parent_chat_message_id: buildMessageId("user-1"),
    });

    act(() => {
      result.current.loadMessages([userMessage, assistantMessage]);
    });

    const mockAsyncGenerator = (async function* () {
      yield { choices: [{ delta: { content: " suffix" } }] };
      yield { type: "metadata" };
    })();
    const continuationEvidence = {
      mutation_id: PERSISTED_MUTATION_ID.CONTINUE_ASSISTANT_MESSAGE,
      persisted_step_kind: PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST,
      conflict_policy: PERSISTED_MUTATION_CONFLICT_POLICY.RETRY_NOOP,
      source: PERSISTED_MUTATION_REVISION_BATON_SOURCE.STREAM_METADATA,
      caller_kind: PERSISTED_MUTATION_CALLER_KIND.CHAT_STREAM_CONTINUE_API,
      session_id: buildSessionId("session-1"),
      session_revision: trustedSessionRevision(2),
      message_id: buildMessageId("persisted-continuation"),
      deleted_source_message_id: buildMessageId("assistant-1"),
      stream_kind: PERSISTED_MUTATION_STREAM_KIND.CONTINUATION,
      replayed: false,
    };

    vi.mocked(createAssistantContinuationStream).mockResolvedValue(mockAsyncGenerator);
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({
        content: " suffix",
        generation_result: { token_usage: { total_tokens: trustedTokenCount(10) } },
      })
      .mockReturnValueOnce({
        content: null,
        session_revision: trustedSessionRevision(2),
        persistence_evidence: continuationEvidence,
        evidence_by_step: {
          [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST]: continuationEvidence,
        },
        persisted_message: {
          id: buildMessageId("persisted-continuation"),
          parent_chat_message_id: buildMessageId("user-1"),
          continuation_source_message_id: null,
          deleted_source_message_id: buildMessageId("assistant-1"),
        },
      });

    let outcome: Awaited<ReturnType<typeof result.current.continueAssistantMessage>> | undefined;
    await act(async () => {
      outcome = await result.current.continueAssistantMessage({
        messageId: buildMessageId("assistant-1"),
        editedContent: "Edited prefix",
        deleteSourceAfterContinue: true,
        signal: new AbortController().signal,
      });
    });

    expect(createChatStream).not.toHaveBeenCalled();
    expect(result.current.messages.map((message) => message.id)).not.toContain(buildMessageId("assistant-1"));
    const continuedMessage = result.current.messages.at(-1);
    expect(continuedMessage && extractDisplayText(continuedMessage)).toBe("Edited prefix suffix");
    expect(continuedMessage?.id).not.toBe(buildMessageId("persisted-continuation"));
    expect(outcome).toMatchObject({
      status: "saved",
      evidenceByStep: {
        [PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST]: expect.objectContaining({
          step: PERSISTED_MUTATION_STEP_KIND.CONTINUATION_MESSAGE_PERSIST,
          sessionId: buildSessionId("session-1"),
          revision: trustedSessionRevision(2),
          messageId: buildMessageId("persisted-continuation"),
          deletedSourceMessageId: buildMessageId("assistant-1"),
        }),
      },
    });
  });
});

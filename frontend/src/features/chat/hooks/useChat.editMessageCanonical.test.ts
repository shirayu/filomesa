import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildStreamPersistedStepEvidence } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { ChatParams, Message } from "@/types/chat";
import { trustedSessionRevision, trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";
import { useChatFacade } from "./useChatFacade";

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
    handleError: (error: unknown, defaultMessage: string): string => {
      if (error instanceof Error) return error.message;
      if (typeof error === "string") return error;
      return defaultMessage;
    },
  }),
}));

vi.mock("@/features/chat/streaming/chatStream", () => ({
  createChatStream: vi.fn(),
  processStreamChunk: vi.fn(),
}));

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    getChatSessionMetadata: vi.fn().mockResolvedValue({
      id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      title: null,
      created_at: "",
      last_activity: "",
      revision: trustedSessionRevision(1),
    }),
    saveSession: vi.fn(),
  },
}));

import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createChatStream, processStreamChunk } from "@/features/chat/streaming/chatStream";

describe("useChatFacade - canonical edit submit", () => {
  const chatParams: ChatParams = {
    temperature: 0.7,
    max_tokens: 100,
  };
  const testQueryClient = new QueryClient();

  const buildMessage = (overrides: Partial<Message> & { text?: string }): Message => {
    const { text, ...rest } = overrides;
    return {
      id: overrides.id ?? buildMessageId("msg-1"),
      role: overrides.role ?? "user",
      parts: [{ type: "text", text: text ?? "" }],
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: new Date().toISOString(),
      isStreaming: false,
      ...rest,
    };
  };

  const buildOriginalBranch = () => ({
    originalUser: buildMessage({
      id: buildMessageId("user-1"),
      role: "user",
      parts: [{ type: "text", text: "Original question" }],
    }),
    originalAssistant: buildMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parts: [{ type: "text", text: "Original answer" }],
      parent_chat_message_id: buildMessageId("user-1"),
    }),
  });

  const mockCanonicalUserSave = (originalUser: Message, originalAssistant: Message) => {
    vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
      const edited = messages.at(-1)!;
      return {
        session: {
          id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          title: null,
          created_at: "",
          last_activity: "",
          revision: trustedSessionRevision(2),
        },
        saved_messages: [originalUser, originalAssistant, { ...edited, id: buildMessageId("user-1-edited") }],
        saved_message_count: 3,
      };
    });
    vi.mocked(chatSessionService.getChatSessionMetadata).mockResolvedValue({
      id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      title: null,
      created_at: "",
      last_activity: "",
      revision: trustedSessionRevision(2),
    });
  };

  const mockStreamChunks = () => {
    vi.mocked(processStreamChunk)
      .mockReturnValueOnce({ content: "Edited answer" })
      .mockImplementationOnce(() => {
        const streamMessages = vi.mocked(createChatStream).mock.calls.at(-1)?.[0].messages ?? [];
        const submittedUserId = streamMessages.at(-1)?.id;
        return {
          content: null,
          session_revision: trustedSessionRevision(3),
          persisted_message: {
            id: buildMessageId("assistant-1-edited"),
            parent_chat_message_id: submittedUserId,
          },
          evidence_by_step: {
            [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildStreamPersistedStepEvidence({
              step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
              sessionId: buildSessionId("session-1"),
              sessionRevision: trustedSessionRevision(3),
              messageId: buildMessageId("assistant-1-edited"),
            }),
          },
        };
      });
  };

  beforeEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
    seedSessionRevisionForTest(buildSessionId("session-1"), 1);
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("uses the saved canonical edited user as the stream target and keeps the resulting branch visible", async () => {
    "user-edit-submit-terminal-visible";
    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("gpt-3.5-turbo"),
        chatParams,
        chatPromptConfig: null,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
        onSessionGone: vi.fn(),
        queryClient: testQueryClient,
      }),
    );
    const { originalUser, originalAssistant } = buildOriginalBranch();

    act(() => {
      result.current.loadMessages([originalUser, originalAssistant]);
    });

    mockCanonicalUserSave(originalUser, originalAssistant);
    vi.mocked(createChatStream).mockResolvedValue(
      (async function* () {
        yield { choices: [{ delta: { content: "Edited answer" } }] };
        yield { type: "metadata" };
      })(),
    );
    mockStreamChunks();

    let editResult: Awaited<ReturnType<typeof result.current.editMessage>> | undefined;
    await act(async () => {
      editResult = await result.current.editMessage({
        source: originalUser,
        textContent: "Edited question",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    const streamMessages = vi.mocked(createChatStream).mock.calls.at(-1)?.[0].messages ?? [];
    expect(streamMessages.at(-1)).toMatchObject({
      id: buildMessageId("user-1-edited"),
      parent_chat_message_id: null,
      edited_source_message_id: buildMessageId("user-1"),
    });
    expect(editResult).toMatchObject({
      status: "saved-and-submitted",
      saveStatus: "saved",
      messageId: buildMessageId("user-1-edited"),
    });
    expect(result.current.activeMessageId).toBe(result.current.messages.at(-1)?.id);
    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId("user-1-edited"),
      expect.any(String),
    ]);
    expect(result.current.messages.at(-1)?.id).not.toBe(buildMessageId("assistant-1-edited"));
    expect(result.current.messages.map((message) => extractDisplayText(message))).toEqual([
      "Edited question",
      "Edited answer",
    ]);
    expect(result.current.messages.at(-1)).toMatchObject({
      role: "assistant",
      parent_chat_message_id: buildMessageId("user-1-edited"),
      isStreaming: false,
    });
  });

  it("keeps the pending stream branch when the user-message save response lands mid-stream", async () => {
    const onSessionSaved = vi.fn();
    const { result } = renderHook(() =>
      useChatFacade({
        selectedModel: trustedWireModelId("gpt-3.5-turbo"),
        chatParams,
        chatPromptConfig: null,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
        onSessionSaved,
        onSessionGone: vi.fn(),
        queryClient: testQueryClient,
      }),
    );
    const { originalUser, originalAssistant } = buildOriginalBranch();

    act(() => {
      result.current.loadMessages([originalUser, originalAssistant]);
    });

    mockCanonicalUserSave(originalUser, originalAssistant);
    let releaseStream: (() => void) | undefined;
    const streamGate = new Promise<void>((resolve) => {
      releaseStream = resolve;
    });
    vi.mocked(createChatStream).mockResolvedValue(
      (async function* () {
        yield { choices: [{ delta: { content: "Edited answer" } }] };
        await streamGate;
        yield { type: "metadata" };
      })(),
    );
    mockStreamChunks();

    let editPromise: ReturnType<typeof result.current.editMessage> | undefined;
    await act(async () => {
      editPromise = result.current.editMessage({
        source: originalUser,
        textContent: "Edited question",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      await vi.waitFor(() => {
        expect(chatSessionService.saveSession).toHaveBeenCalled();
        expect(processStreamChunk).toHaveBeenCalled();
      });
    });

    // The user-message save has resolved, but the assistant stream is still
    // pending: the save response must not replace the visible stream branch.
    expect(onSessionSaved).not.toHaveBeenCalled();
    expect(result.current.messages.map((message) => extractDisplayText(message))).toEqual([
      "Edited question",
      "Edited answer",
    ]);
    expect(result.current.messages.at(-1)).toMatchObject({
      role: "assistant",
      parent_chat_message_id: buildMessageId("user-1-edited"),
    });
    expect(result.current.isLoading).toBe(true);

    await act(async () => {
      releaseStream?.();
      await editPromise;
    });

    expect(onSessionSaved).not.toHaveBeenCalled();
    expect(result.current.messages.map((message) => message.id)).toEqual([
      buildMessageId("user-1-edited"),
      expect.any(String),
    ]);
    expect(result.current.messages.at(-1)?.id).not.toBe(buildMessageId("assistant-1-edited"));
    expect(result.current.messages.at(-1)).toMatchObject({
      role: "assistant",
      parent_chat_message_id: buildMessageId("user-1-edited"),
      isStreaming: false,
    });
  });
});

import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMutationResponsePersistenceEvidence } from "@/features/chat/persistence/evidence";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import {
  applyChatPageStateOverrides,
  type ChatPageStateOverrides,
  createChatPageStateFixture,
} from "./__tests__/chatPageStateFixture";
import { useChatSaveStatusController } from "./chatSaveStatus";
import { useChatPageHandlers } from "./useChatPageHandlers";

type ChatPageState = Parameters<typeof useChatPageHandlers>[0];

const createMessage = (): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "hi" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2024-01-01T00:00:00Z",
});

const createState = (overrides: ChatPageStateOverrides = {}): ChatPageState => {
  const state = createChatPageStateFixture();
  state.session.sessionId = buildSessionId("session-1");
  state.session.currentSessionId = buildSessionId("session-1");
  return applyChatPageStateOverrides(state, overrides);
};

describe("useChatPageHandlers save status transitions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useRealTimers();
  });

  it("marks edit failure results as unsaved without treating resolved promises as saved", async () => {
    const editError = new Error("save failed as value");
    const state = createState({
      chat: { actions: { editMessage: vi.fn().mockResolvedValue({ status: "failed", error: editError }) } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await expect(
        result.current.handleEditMessage({
          source: createMessage(),
          textContent: "broken",
          imageParts: [],
          audioParts: [],
          textAttachmentParts: [],
          action: "save",
          boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
        }),
      ).resolves.toMatchObject({ status: "failed", error: editError });
    });

    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalled();
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
  });

  it("does not clear unsaved state for unchanged, rejected, noop, or aborted results", async () => {
    const controller = new AbortController();
    controller.abort();
    const editMessage = vi
      .fn()
      .mockResolvedValueOnce({ status: "unchanged" })
      .mockResolvedValueOnce({ status: "rejected", reason: "invalid" });
    const state = createState({
      session: { savingState: "unsaved" },
      chat: {
        actions: {
          editMessage,
          regenerateAssistantMessage: vi.fn().mockResolvedValue({ status: "noop", notify: false }),
          continueAssistantMessage: vi.fn().mockResolvedValue({ status: "aborted" }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleEditMessage({
        source: createMessage(),
        textContent: "hi",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      await result.current.handleEditMessage({
        source: createMessage(),
        textContent: "",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
      await result.current.handleRegenerateMessage(buildMessageId("assistant-1"));
      await result.current.handleContinueMessage({
        messageId: buildMessageId("assistant-1"),
        signal: controller.signal,
      });
    });

    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
    expect(state.session.saveStatusController.resetForBoundaryChange).not.toHaveBeenCalled();
  });

  it("marks failed regenerate, continuation, and resend outcomes as unsaved", async () => {
    const state = createState({
      chat: {
        actions: {
          regenerateAssistantMessage: vi.fn().mockResolvedValue({ status: "failed" }),
          continueAssistantMessage: vi.fn().mockResolvedValue({ status: "failed" }),
          resendUserMessage: vi.fn().mockResolvedValue({ status: "failed" }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleRegenerateMessage(buildMessageId("assistant-1"));
      await result.current.handleContinueMessage({
        messageId: buildMessageId("assistant-1"),
        signal: new AbortController().signal,
      });
      await result.current.handleResendUserMessage(buildMessageId("user-1"));
    });

    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalledTimes(3);
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
  });

  it("marks failed regular send outcomes as unsaved", async () => {
    const state = createState({
      chat: {
        actions: {
          sendMessage: vi.fn().mockResolvedValue({
            admission: "admitted",
            status: "failed",
            failedStep: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
          }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleSendMessage("hello");
    });

    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalled();
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
  });

  it("does not classify a send blocked before admission as an unsaved persisted action", async () => {
    const state = createState({
      chat: {
        actions: {
          sendMessage: vi.fn().mockResolvedValue({
            admission: "blocked-before-admission",
            reason: "session-mutation-gate",
          }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleSendMessage("retained draft");
    });

    expect(state.session.saveStatusController.markUnsaved).not.toHaveBeenCalled();
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
  });

  it("does not mark saved results as saved without persistence evidence", async () => {
    const state = createState({
      chat: {
        actions: {
          editMessage: vi.fn().mockResolvedValue({
            status: "saved",
            messageId: buildMessageId("msg-2"),
          }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleEditMessage({
        source: createMessage(),
        textContent: "edited",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalled();
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
  });

  it("marks saved results as saved only when evidence matches the current session", async () => {
    const state = createState({
      chat: {
        actions: {
          editMessage: vi.fn().mockResolvedValue({
            status: "saved",
            messageId: buildMessageId("msg-2"),
            persistenceEvidence: createMutationResponsePersistenceEvidence({
              sessionId: buildSessionId("session-1"),
              revision: trustedSessionRevision(1),
              step: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
              messageId: buildMessageId("msg-2"),
            }),
          }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleEditMessage({
        source: createMessage(),
        textContent: "edited",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    expect(state.session.saveStatusController.markSaved).toHaveBeenCalled();
    expect(state.session.saveStatusController.markUnsaved).not.toHaveBeenCalled();
  });

  it("marks edit submit saved only when edit and assistant evidence both cover the current session", async () => {
    const state = createState({
      chat: {
        actions: {
          editMessage: vi.fn().mockResolvedValue({
            status: "saved-and-submitted",
            messageId: "msg-2",
            saveStatus: "saved",
            persistenceEvidenceByStep: {
              [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: createMutationResponsePersistenceEvidence({
                sessionId: buildSessionId("session-1"),
                revision: trustedSessionRevision(1),
                step: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
                messageId: buildMessageId("msg-2"),
              }),
              [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: createMutationResponsePersistenceEvidence({
                sessionId: buildSessionId("session-1"),
                revision: trustedSessionRevision(2),
                step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
                messageId: buildMessageId("assistant-1"),
              }),
            },
            expectedMessageIdByStep: {
              [PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE]: buildMessageId("msg-2"),
              [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: buildMessageId("assistant-1"),
            },
          }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleEditMessage({
        source: createMessage(),
        textContent: "edited",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    expect(state.session.saveStatusController.markSaved).toHaveBeenCalled();
    expect(state.session.saveStatusController.markUnsaved).not.toHaveBeenCalled();
  });

  it("marks edit submit stream failure as unsaved without treating submission as saved", async () => {
    const state = createState({
      chat: {
        actions: {
          editMessage: vi.fn().mockResolvedValue({
            status: "saved-and-submitted",
            messageId: "msg-2",
            saveStatus: "failed",
          }),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleEditMessage({
        source: createMessage(),
        textContent: "edited",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save-and-submit",
        boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
      });
    });

    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalled();
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
  });

  it("keeps unsaved when an older saved timer fires after a later failure", () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => useChatSaveStatusController());

    act(() => {
      result.current.markSaved();
      result.current.markUnsaved();
    });
    expect(result.current.savingState).toBe("unsaved");

    act(() => {
      vi.advanceTimersByTime(2000);
    });

    expect(result.current.savingState).toBe("unsaved");
  });

  it("clears pending saved timer on unmount", () => {
    vi.useFakeTimers();
    const clearTimeoutSpy = vi.spyOn(globalThis, "clearTimeout");
    const { result, unmount } = renderHook(() => useChatSaveStatusController());

    act(() => {
      result.current.markSaved();
    });
    unmount();

    expect(clearTimeoutSpy).toHaveBeenCalled();
  });
});

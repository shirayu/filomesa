import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import {
  closeSessionMutationGate,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { testMessageId } from "@/features/chat/test-utils";
import { buildMessageId, buildSessionId, buildSessionRevision, buildUserId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { USER_MESSAGE_SUBMITTED_SOURCE_KIND } from "@/types/workflow/contracts.gen";
import { useChatMessageActions } from "./useChatMessageActions";
import { failedStreamState, setupUseChatMessageActionsTest } from "./useChatMessageActions.testUtils";

vi.mock("@/features/chat/sessions/chatSessionService", () => ({
  chatSessionService: {
    saveSession: vi.fn(),
    getChatSessionMetadata: vi.fn().mockResolvedValue({ revision: 1 }),
  },
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    normalizeError: (error: unknown, fallback: string) => ({
      source: "client" as const,
      message: error instanceof Error ? error.message : fallback,
      retryable: false,
    }),
    handleError: vi.fn(),
  }),
}));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("useChatMessageActions resendUserMessage", () => {
  let testState: ReturnType<typeof setupUseChatMessageActionsTest>;

  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    testState = setupUseChatMessageActionsTest();
  });

  it("does not create an optimistic resend when a rendered handler runs after the session gate closes", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    const resendUserMessage = result.current.resendUserMessage;
    act(() => closeSessionMutationGate(mockDeps.currentSessionId!));

    await expect(resendUserMessage(testMessageId("user-1"))).resolves.toEqual({
      status: "noop",
      notify: false,
    });

    expect(mockCallbacks.addMessage).not.toHaveBeenCalled();
    expect(mockCallbacks.setActiveMessageId).not.toHaveBeenCalled();
    expect(mockCallbacks.setMessageOperationState).not.toHaveBeenCalled();
    expect(chatSessionService.saveSession).not.toHaveBeenCalled();
  });

  it("should resend user message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.resendUserMessage(testMessageId("user-1"))).resolves.toMatchObject({
      status: "saved",
      actionKind: "resend-user-message",
      evidenceByStep: {
        [PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST]: {
          kind: "mutation-response",
          sessionId: buildSessionId("session-1"),
          revision: trustedSessionRevision(3),
          step: PERSISTED_MUTATION_STEP_KIND.USER_MESSAGE_PERSIST,
        },
        [PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST]: {
          kind: "stream-metadata",
          sessionId: buildSessionId("session-1"),
          revision: trustedSessionRevision(2),
          step: PERSISTED_MUTATION_STEP_KIND.ASSISTANT_MESSAGE_PERSIST,
          messageId: expect.any(String),
        },
      },
    });
    expect(mockCallbacks.setResendingMessageId).toHaveBeenCalledWith(testMessageId("user-1"));
    expect(mockCallbacks.setMessageOperationState).toHaveBeenCalledWith({
      type: "resending",
      messageId: testMessageId("user-1"),
    });
    expect(mockCallbacks.addMessage).toHaveBeenCalled();
    expect(mockDeps.executeAssistantStream).toHaveBeenCalled();
  });

  it("triggers user-message-submitted automation with the message-resend source kind", async () => {
    const { mockCallbacks, mockDeps } = testState;
    mockDeps.hasUserMessageSubmittedAutomation = true;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.resendUserMessage(testMessageId("user-1"));
    expect(mockDeps.triggerUserMessageSubmitted).toHaveBeenCalledWith(
      expect.objectContaining({ role: "user" }),
      expect.objectContaining({ kind: USER_MESSAGE_SUBMITTED_SOURCE_KIND.MESSAGE_RESEND }),
    );
  });

  it("should throw error for non-user message", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await expect(result.current.resendUserMessage(testMessageId("assistant-1"))).rejects.toThrow(
      "Invalid message for resend",
    );
  });

  it("returns failed when resend assistant stream reports a terminal failure without rejecting", async () => {
    const { mockCallbacks, mockDeps } = testState;
    vi.mocked(mockDeps.executeAssistantStream).mockResolvedValueOnce(failedStreamState);
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));

    await expect(result.current.resendUserMessage(testMessageId("user-1"))).resolves.toMatchObject({
      status: "failed",
    });
  });

  it("should reset state in finally block", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.resendUserMessage(testMessageId("user-1"));
    expect(mockCallbacks.setResendingMessageId).toHaveBeenCalledWith(null);
    expect(mockCallbacks.setMessageOperationState).toHaveBeenCalledWith({ type: "idle" });
  });

  it("applies canonical resent message when saved_messages order differs", async () => {
    const { mockCallbacks, mockDeps } = testState;
    vi.mocked(chatSessionService.saveSession).mockImplementation(async (messages) => {
      const typedMessages = messages;
      const resent = typedMessages[typedMessages.length - 1]!;
      return {
        session: {
          id: buildSessionId("session-1"),
          user_id: buildUserId("user-1"),
          title: null,
          created_at: "2024-01-01T00:00:00Z",
          last_activity: "2024-01-01T00:00:00Z",
          revision: buildSessionRevision(3),
        },
        saved_message_count: typedMessages.length,
        saved_messages: [{ ...resent, id: buildMessageId("db-resent-id") }, typedMessages[0], typedMessages[1]],
      };
    });
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.resendUserMessage(testMessageId("user-1"));
    const resentMessage = vi.mocked(mockCallbacks.addMessage).mock.calls[0]?.[0];
    expect(resentMessage.id).toBeTruthy();
    expect(mockCallbacks.applyCanonicalMessage).toHaveBeenCalledWith(
      resentMessage.id,
      expect.objectContaining({ id: buildMessageId("db-resent-id") }),
    );
    expect(mockDeps.onSessionSaved).not.toHaveBeenCalled();
  });

  it("should send correct payload when resending first message with reply", async () => {
    const { mockCallbacks, mockDeps } = testState;
    const { result } = renderHook(() => useChatMessageActions(mockCallbacks, mockDeps));
    await result.current.resendUserMessage(testMessageId("user-1"));
    expect(mockDeps.buildRequestMessages).toHaveBeenCalled();
    const buildCall = vi.mocked(mockDeps.buildRequestMessages).mock.calls[0];
    const historyMessages = buildCall[0];
    const currentMessage = buildCall[1];
    expect(historyMessages).toEqual([]);
    expect(extractDisplayText(currentMessage)).toBe("Hello");
    expect(currentMessage.role).toBe("user");
  });
});

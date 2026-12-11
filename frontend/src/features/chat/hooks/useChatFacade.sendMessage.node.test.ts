import { afterEach, describe, expect, it, vi } from "vitest";
import {
  closeSessionMutationGate,
  resetChatSaveCoordinatorForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { MESSAGE_ROLE, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { USER_MESSAGE_SUBMITTED_SOURCE_KIND } from "@/types/workflow/contracts.gen";
import { type SendMessageWithAutomationInput, sendMessageWithAutomation } from "./useChatFacade.sendMessage";

const buildMalformedSavedMessages = (caseName: string, message: Message) => {
  switch (caseName) {
    case "missing saved_messages":
      return undefined;
    case "empty saved_messages":
      return [];
    case "non-matching saved message":
      return [{ ...message, id: buildMessageId("canonical-non-match"), parts: [{ type: "text", text: "other" }] }];
    default:
      return [
        { ...message, id: buildMessageId("canonical-ambiguous-a") },
        { ...message, id: buildMessageId("canonical-ambiguous-b") },
      ];
  }
};

describe("sendMessageWithAutomation", () => {
  afterEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  it("triggers user-message-submitted automation with the chat-input source kind", async () => {
    const triggerUserMessageSubmitted = vi.fn().mockResolvedValue(undefined);
    await sendMessageWithAutomation({
      inputValue: "Hello",
      role: MESSAGE_ROLE.USER,
      isLoading: false,
      sessionId: undefined,
      messages: [],
      hasUserMessageSubmittedAutomation: true,
      addMessage: vi.fn(),
      triggerUserMessageSubmitted,
      executeAssistantStream: vi.fn().mockResolvedValue(null),
      buildRequestMessages: vi.fn(() => []),
    });
    expect(triggerUserMessageSubmitted).toHaveBeenCalledWith(
      expect.objectContaining({ role: MESSAGE_ROLE.USER }),
      expect.objectContaining({ kind: USER_MESSAGE_SUBMITTED_SOURCE_KIND.CHAT_INPUT }),
    );
  });

  it("signals admission exactly once before optimistic messages and stream work start", async () => {
    const callOrder: string[] = [];
    const triggerUserMessageSubmitted = vi.fn();
    const result = await sendMessageWithAutomation({
      inputValue: "Admitted draft",
      role: MESSAGE_ROLE.USER,
      isLoading: false,
      sessionId: undefined,
      messages: [],
      hasUserMessageSubmittedAutomation: false,
      addMessage: vi.fn(() => callOrder.push("message")),
      triggerUserMessageSubmitted,
      executeAssistantStream: vi.fn(async () => {
        callOrder.push("stream");
        return null;
      }),
      buildRequestMessages: vi.fn(() => []),
      onAdmitted: vi.fn(() => callOrder.push("admitted")),
    });

    expect(callOrder).toEqual(["admitted", "message", "message", "stream"]);
    expect(result).toMatchObject({ admission: "admitted" });
  });

  it("marks a response-generating send pending before the user message and clears it after the stream", async () => {
    const pendingChanges: boolean[] = [];
    const result = await sendMessageWithAutomation({
      inputValue: "Generate a response",
      role: MESSAGE_ROLE.USER,
      isLoading: false,
      sessionId: undefined,
      messages: [],
      hasUserMessageSubmittedAutomation: false,
      addMessage: vi.fn(),
      triggerUserMessageSubmitted: vi.fn(),
      executeAssistantStream: vi.fn().mockResolvedValue(null),
      buildRequestMessages: vi.fn(() => []),
      onGenerationPendingChange: (pending) => pendingChanges.push(pending),
    });

    expect(result).toMatchObject({ admission: "admitted" });
    expect(pendingChanges).toEqual([true, false]);
  });

  it("does not mark a no-generation user message as response pending", async () => {
    const onGenerationPendingChange = vi.fn();
    const result = await sendMessageWithAutomation({
      inputValue: "Keep this note",
      role: MESSAGE_ROLE.USER,
      shouldGenerateResponse: false,
      isLoading: false,
      sessionId: undefined,
      messages: [],
      hasUserMessageSubmittedAutomation: false,
      addMessage: vi.fn(),
      triggerUserMessageSubmitted: vi.fn(),
      executeAssistantStream: vi.fn().mockResolvedValue(null),
      buildRequestMessages: vi.fn(() => []),
      onGenerationPendingChange,
    });

    expect(result).toMatchObject({ admission: "admitted" });
    expect(onGenerationPendingChange).not.toHaveBeenCalled();
  });

  it("persists a non-generating message and returns canonical save evidence", async () => {
    const sessionId = buildSessionId("session-save-only");
    const canonicalId = buildMessageId("canonical-note");
    const addMessage = vi.fn();
    const applyCanonicalMessage = vi.fn();
    const triggerUserMessageSubmitted = vi.fn();
    const saveOnlyMessage = vi.fn(
      async (messages: Parameters<NonNullable<SendMessageWithAutomationInput["saveOnlyMessage"]>>[0]) => {
        const message = messages.at(-1)!;
        return {
          session: {
            id: sessionId,
            user_id: buildUserId("user-1"),
            title: null,
            created_at: "2026-02-20T00:00:00Z",
            last_activity: "2026-02-20T00:00:00Z",
            revision: trustedSessionRevision(2),
          },
          saved_message_count: messages.length,
          saved_messages: [{ ...message, id: canonicalId, session_id: sessionId, user_id: buildUserId("user-1") }],
        };
      },
    );

    const result = await sendMessageWithAutomation({
      inputValue: "Keep this note",
      role: MESSAGE_ROLE.USER,
      shouldGenerateResponse: false,
      isLoading: false,
      sessionId,
      messages: [],
      hasUserMessageSubmittedAutomation: true,
      addMessage,
      triggerUserMessageSubmitted,
      executeAssistantStream: vi.fn(),
      buildRequestMessages: vi.fn(() => []),
      saveOnlyMessage,
      applyCanonicalMessage,
    });

    expect(saveOnlyMessage).toHaveBeenCalledOnce();
    expect(triggerUserMessageSubmitted).not.toHaveBeenCalled();
    expect(applyCanonicalMessage).toHaveBeenCalledWith(
      addMessage.mock.calls[0]![0].id,
      expect.objectContaining({ id: canonicalId }),
    );
    expect(result).toMatchObject({
      admission: "admitted",
      status: "saved",
      actionKind: "save-only-message",
      sessionId,
    });
  });

  it.each(["missing saved_messages", "empty saved_messages", "non-matching saved message", "ambiguous saved messages"])(
    "fails closed when the save response has %s",
    async (caseName) => {
      const sessionId = buildSessionId("session-invalid-save-response");
      const addMessage = vi.fn();
      const applyCanonicalMessage = vi.fn();
      const onSessionSaved = vi.fn();
      const saveOnlyMessage = vi.fn(
        async (messages: Parameters<NonNullable<SendMessageWithAutomationInput["saveOnlyMessage"]>>[0]) => {
          const message = messages.at(-1)!;
          const savedMessages = buildMalformedSavedMessages(caseName, message);
          const response = {
            session: {
              id: sessionId,
              user_id: buildUserId("user-1"),
              title: null,
              created_at: "2026-02-20T00:00:00Z",
              last_activity: "2026-02-20T00:00:00Z",
              revision: trustedSessionRevision(2),
            },
            saved_message_count: messages.length,
            saved_messages: savedMessages ?? [],
          };
          if (savedMessages === undefined) Reflect.deleteProperty(response, "saved_messages");
          return response;
        },
      );

      const result = await sendMessageWithAutomation({
        inputValue: "Keep this note",
        role: MESSAGE_ROLE.USER,
        shouldGenerateResponse: false,
        isLoading: false,
        sessionId,
        messages: [],
        hasUserMessageSubmittedAutomation: true,
        addMessage,
        triggerUserMessageSubmitted: vi.fn(),
        executeAssistantStream: vi.fn(),
        buildRequestMessages: vi.fn(() => []),
        saveOnlyMessage,
        applyCanonicalMessage,
        onSessionSaved,
      });

      expect(result).toEqual({
        admission: "admitted",
        status: "failed",
        failedStep: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
      });
      expect(applyCanonicalMessage).not.toHaveBeenCalled();
      expect(onSessionSaved).not.toHaveBeenCalled();
    },
  );

  it.each([MESSAGE_ROLE.USER, MESSAGE_ROLE.ASSISTANT, MESSAGE_ROLE.SYSTEM])(
    "uses the same canonical save contract for %s messages",
    async (role) => {
      const sessionId = buildSessionId(`session-save-${role}`);
      const canonicalId = buildMessageId(`canonical-${role}`);
      const addMessage = vi.fn();
      const applyCanonicalMessage = vi.fn();
      const saveOnlyMessage = vi.fn(
        async (messages: Parameters<NonNullable<SendMessageWithAutomationInput["saveOnlyMessage"]>>[0]) => ({
          session: {
            id: sessionId,
            user_id: buildUserId("user-1"),
            title: null,
            created_at: "2026-02-20T00:00:00Z",
            last_activity: "2026-02-20T00:00:00Z",
            revision: trustedSessionRevision(2),
          },
          saved_message_count: messages.length,
          saved_messages: [
            { ...messages.at(-1)!, id: canonicalId, session_id: sessionId, user_id: buildUserId("user-1") },
          ],
        }),
      );

      const result = await sendMessageWithAutomation({
        inputValue: `${role} note`,
        role,
        shouldGenerateResponse: false,
        isLoading: false,
        sessionId,
        messages: [],
        hasUserMessageSubmittedAutomation: true,
        addMessage,
        triggerUserMessageSubmitted: vi.fn(),
        executeAssistantStream: vi.fn(),
        buildRequestMessages: vi.fn(() => []),
        saveOnlyMessage,
        applyCanonicalMessage,
      });

      expect(result).toMatchObject({ admission: "admitted", status: "saved", sessionId });
      expect(applyCanonicalMessage).toHaveBeenCalledWith(
        addMessage.mock.calls[0]![0].id,
        expect.objectContaining({ id: canonicalId, role }),
      );
    },
  );

  it("rejects a send before adding any optimistic message when the session's mutation gate is closed", async () => {
    const sessionId = buildSessionId("session-gate-closed");
    closeSessionMutationGate(sessionId);
    const addMessage = vi.fn();
    const triggerUserMessageSubmitted = vi.fn().mockResolvedValue(undefined);
    const executeAssistantStream = vi.fn().mockResolvedValue(null);

    const result = await sendMessageWithAutomation({
      inputValue: "Hello while gate is closed",
      role: MESSAGE_ROLE.USER,
      isLoading: false,
      sessionId,
      messages: [],
      hasUserMessageSubmittedAutomation: true,
      addMessage,
      triggerUserMessageSubmitted,
      executeAssistantStream,
      buildRequestMessages: vi.fn(() => []),
    });

    expect(result).toEqual({ admission: "blocked-before-admission", reason: "session-mutation-gate" });
    expect(addMessage).not.toHaveBeenCalled();
    expect(triggerUserMessageSubmitted).not.toHaveBeenCalled();
    expect(executeAssistantStream).not.toHaveBeenCalled();
  });
});

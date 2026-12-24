import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createMutationResponsePersistenceEvidence } from "@/features/chat/persistence/evidence";
import { CHAT_BOUNDARY_KEYS, createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { ChatTreeNode, Message } from "@/types/chat";
import { trustedModelAnnotationKey, trustedSessionRevision, trustedWireModelId } from "@/types/semantic-types.gen";
import {
  applyChatPageStateOverrides,
  type ChatPageStateOverrides,
  createChatPageStateFixture,
} from "./__tests__/chatPageStateFixture";
import type { ChatSaveStatusController } from "./chatSaveStatus";
import { useChatPageHandlers } from "./useChatPageHandlers";

type ChatPageState = Parameters<typeof useChatPageHandlers>[0];

const createMockSaveStatusController = (): ChatSaveStatusController => ({
  savingState: "idle",
  markSaving: vi.fn(),
  markSaved: vi.fn(),
  markUnsaved: vi.fn(),
  markError: vi.fn(),
  markOffline: vi.fn(),
  resetForBoundaryChange: vi.fn(),
});

const createState = (overrides: ChatPageStateOverrides = {}): ChatPageState => {
  const queryClient = { invalidateQueries: vi.fn() };
  const baseState = {
    session: {
      sessionId: undefined,
      currentSessionId: undefined,
      pendingActiveMessageIdAfterDeleteRef: { current: undefined },
      isTempMode: false,
      tempChatTitle: null,
      setTempChatTitle: vi.fn(),
      savingState: "idle",
      saveStatusController: createMockSaveStatusController(),
      saveTempChat: vi.fn(),
      isSavingTempChat: false,
    },
    chat: {
      data: {
        messages: [],
        allMessages: [],
        activeMessageId: null,
        isLoading: false,
        chatTree: { roots: [], nodeMap: new Map() },
        streamingMessageId: null,
        regeneratingMessageId: null,
        resendingMessageId: null,
        loadChatHistory: vi.fn(),
        setActiveMessageId: vi.fn(),
      },
      actions: {
        sendMessage: vi.fn().mockResolvedValue({ admission: "admitted", status: "noop" }),
        regenerateAssistantMessage: vi.fn(),
        continueAssistantMessage: vi.fn(),
        editMessage: vi.fn(),
        stopMessage: vi.fn(),
        clearChat: vi.fn(),
        updateMessageId: vi.fn(),
        resendUserMessage: vi.fn(),
        removeMessage: vi.fn(),
        removeMessageWithSiblings: vi.fn(),
      },
    },
    ui: {
      selectedRole: "user",
      setSelectedRole: vi.fn(),
      textareaRef: { current: null },
      memoEditorOpen: false,
      setMemoEditorOpen: vi.fn(),
      isParametersSidebarOpen: false,
      setIsParametersSidebarOpen: vi.fn(),
      registerScrollToLatest: vi.fn(),
      scrollToLatest: vi.fn(),
      registerModelSelectToggle: vi.fn(),
    },
    models: {
      availableModels: [],
      selectedModel: trustedWireModelId("model-1"),
      isLoadingModels: false,
      selectModel: vi.fn(),
      runningModels: [],
      getModelState: vi.fn(),
      toggleModelPower: vi.fn(),
      refreshModels: vi.fn(),
      acquireModelLease: vi.fn(),
      releaseCurrentTabModelLease: vi.fn(),
      releaseAllModelLeases: vi.fn().mockResolvedValue("released"),
      syncWithRunningModels: vi.fn(),
      sortedModels: [],
      modelState: {},
      updateModelPreference: vi.fn(),
    },
    helpers: {
      mergeChatParams: vi.fn(),
      queryClient,
      handleError: vi.fn(),
      handleSuccess: vi.fn(),
      navigate: vi.fn(),
      t: (key: string) => key,
    },
  };

  void baseState;
  const state = createChatPageStateFixture();
  state.models.selectedModel = trustedWireModelId("model-1");
  return applyChatPageStateOverrides(state, overrides);
};

describe("useChatPageHandlers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useRealTimers();
  });

  it("merges chat params when selecting a model without a session", () => {
    const state = createState({
      session: { sessionId: undefined },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    result.current.handleModelSelection(trustedWireModelId("model-2"));

    expect(state.helpers.mergeChatParams).toHaveBeenCalledWith({ model: "model-2" });
    expect(state.models.selectModel).toHaveBeenCalledWith(trustedWireModelId("model-2"));
  });

  it("runs simple UI and model handlers", () => {
    const focus = vi.fn();
    const state = createState({
      ui: { textareaRef: { current: Object.assign(document.createElement("textarea"), { focus }) } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    result.current.handleToggleModelPowerClick();
    result.current.handleAcquireModelLeaseClick();
    result.current.focusTextarea();
    result.current.handleRoleChange("system");

    expect(state.models.toggleModelPower).toHaveBeenCalledWith("model-1", state.models.refreshModels);
    expect(state.models.acquireModelLease).toHaveBeenCalledWith("model-1");
    expect(focus).toHaveBeenCalled();
    expect(state.ui.setSelectedRole).toHaveBeenCalledWith("system");
  });

  it("sends a message", () => {
    const state = createState();
    const { result } = renderHook(() => useChatPageHandlers(state));

    result.current.handleSendMessage("hello");

    expect(state.chat.actions.sendMessage).toHaveBeenCalledWith("hello", "user", {
      shouldGenerateResponse: true,
      attachmentParts: undefined,
      onAdmitted: undefined,
    });
  });

  it("skips sending when input is empty", () => {
    const state = createState();
    const { result } = renderHook(() => useChatPageHandlers(state));

    result.current.handleSendMessage("   ");

    expect(state.chat.actions.sendMessage).not.toHaveBeenCalled();
  });

  it("skips sending when chat is loading", () => {
    const state = createState({
      chat: { data: { isLoading: true } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    result.current.handleSendMessage("hello");

    expect(state.chat.actions.sendMessage).not.toHaveBeenCalled();
  });

  it("reports a visible failure when the session mutation gate blocks admission", async () => {
    const sendMessage = vi
      .fn()
      .mockResolvedValue({ admission: "blocked-before-admission", reason: "session-mutation-gate" });
    const state = createState({
      chat: { actions: { sendMessage } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    const response = await act(async () => result.current.handleSendMessage("hello"));

    expect(response).toEqual({ admission: "blocked-before-admission", reason: "session-mutation-gate" });
    expect(state.helpers.handleError).toHaveBeenCalledWith(expect.any(Error), "chat.failure.sendBlocked");
    expect(state.session.saveStatusController.markSaved).not.toHaveBeenCalled();
  });

  it("reports a visible failure when admission is rejected because the facade is busy", async () => {
    const sendMessage = vi.fn().mockResolvedValue({ admission: "not-requested", reason: "busy", status: "noop" });
    const state = createState({
      chat: { actions: { sendMessage } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => result.current.handleSendMessage("hello"));

    expect(state.helpers.handleError).toHaveBeenCalledWith(expect.any(Error), "chat.failure.sendBlocked");
  });

  it("does not report a failure when admission succeeds", async () => {
    const sendMessage = vi.fn().mockResolvedValue({ admission: "admitted", status: "noop" });
    const state = createState({
      chat: { actions: { sendMessage } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => result.current.handleSendMessage("hello"));

    expect(state.helpers.handleError).not.toHaveBeenCalled();
  });

  it("reports an error when editing without a ready session", async () => {
    const state = createState({
      session: { currentSessionId: undefined, isTempMode: false },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    const message: Message = {
      id: buildMessageId("msg-1"),
      role: "user",
      parts: [{ type: "text", text: "hi" }],
      session_id: null,
      user_id: null,
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    };

    await act(async () => {
      const response = await result.current.handleEditMessage({
        source: message,
        textContent: "updated",
        imageParts: [],
        audioParts: [],
        textAttachmentParts: [],
        action: "save",
        boundaryKey: CHAT_BOUNDARY_KEYS.new,
      });
      expect(response).toEqual({ status: "rejected", reason: "boundary" });
    });

    expect(state.helpers.handleError).toHaveBeenCalled();
    expect(state.chat.actions.editMessage).not.toHaveBeenCalled();
  });

  it("returns edited message id and reports edit failures", async () => {
    const message: Message = {
      id: buildMessageId("msg-1"),
      role: "user",
      parts: [{ type: "text", text: "hi" }],
      session_id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    };
    const editError = new Error("edit failed");
    const persistenceEvidence = createMutationResponsePersistenceEvidence({
      sessionId: buildSessionId("session-1"),
      revision: trustedSessionRevision(1),
      step: PERSISTED_MUTATION_STEP_KIND.MESSAGE_SAVE,
      messageId: buildMessageId("msg-2"),
    });
    const editMessage = vi
      .fn()
      .mockResolvedValueOnce({ status: "saved", messageId: buildMessageId("msg-2"), persistenceEvidence })
      .mockRejectedValueOnce(editError);
    const state = createState({
      session: { currentSessionId: buildSessionId("session-1"), isTempMode: false },
      chat: { actions: { editMessage } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await expect(
        result.current.handleEditMessage({
          source: message,
          textContent: "updated",
          imageParts: [],
          audioParts: [],
          textAttachmentParts: [],
          action: "save-and-submit",
          boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
        }),
      ).resolves.toMatchObject({ status: "saved", messageId: buildMessageId("msg-2") });
      await expect(
        result.current.handleEditMessage({
          source: message,
          textContent: "broken",
          imageParts: [],
          audioParts: [],
          textAttachmentParts: [],
          action: "save",
          boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
        }),
      ).resolves.toMatchObject({ status: "failed", error: editError });
    });

    expect(editMessage).toHaveBeenCalledWith({
      source: message,
      textContent: "updated",
      imageParts: [],
      audioParts: [],
      textAttachmentParts: [],
      action: "save-and-submit",
      boundaryKey: createSessionChatBoundaryKey(buildSessionId("session-1")),
    });
    expect(state.helpers.handleError).toHaveBeenCalledWith(editError, "chat.edit.failed");
    expect(state.session.saveStatusController.markSaved).toHaveBeenCalled();
    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalled();
  });

  it("reports an error when regenerate fails", async () => {
    const error = new Error("boom");
    const state = createState({
      chat: { actions: { regenerateAssistantMessage: vi.fn().mockRejectedValue(error) } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleRegenerateMessage(buildMessageId("msg-1"));
    });

    expect(state.helpers.handleError).toHaveBeenCalledWith(error, "chat.regenerate.failed");
    expect(state.session.saveStatusController.markUnsaved).not.toHaveBeenCalled();
  });

  it("reports an error when resending without a ready session", async () => {
    const state = createState({
      session: { currentSessionId: undefined, isTempMode: false },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleResendUserMessage(buildMessageId("msg-1"));
    });

    expect(state.helpers.handleError).toHaveBeenCalledWith(expect.any(Error), "chat.sessionNotReady");
    expect(state.chat.actions.resendUserMessage).not.toHaveBeenCalled();
  });

  it("routes save memo failures through handleError and rethrows", async () => {
    const error = new Error("save failed");
    const modelAnnotationKey = trustedModelAnnotationKey("mk1:model-1:aaaaaaaa");
    const state = createState({
      models: { updateModelPreference: vi.fn().mockRejectedValue(error), selectedModel: trustedWireModelId("model-1") },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await expect(result.current.handleSaveMemo({ notes: "remember this" }, modelAnnotationKey)).rejects.toThrow(error);

    expect(state.models.updateModelPreference).toHaveBeenCalledWith(modelAnnotationKey, { notes: "remember this" });
    expect(state.helpers.handleError).toHaveBeenCalledWith(error, "models.annotation.saveFailed");
  });

  it("does not toggle model power or lock without a selected model", () => {
    const state = createState({
      models: { selectedModel: null },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    result.current.handleToggleModelPowerClick();
    result.current.handleAcquireModelLeaseClick();

    expect(state.models.toggleModelPower).not.toHaveBeenCalled();
    expect(state.models.acquireModelLease).not.toHaveBeenCalled();
  });

  it("handles resend and continue failures without mutating session state", async () => {
    const continueError = new Error("continue failed");
    const resendError = new Error("resend failed");
    const state = createState({
      session: { currentSessionId: buildSessionId("session-1"), isTempMode: false },
      chat: {
        actions: {
          continueAssistantMessage: vi.fn().mockRejectedValue(continueError),
          resendUserMessage: vi.fn().mockRejectedValue(resendError),
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await expect(
        result.current.handleContinueMessage({
          messageId: buildMessageId("msg-1"),
          signal: new AbortController().signal,
        }),
      ).rejects.toThrow("continue failed");
      await result.current.handleResendUserMessage(buildMessageId("msg-2"));
    });

    expect(state.helpers.handleError).toHaveBeenCalledWith(continueError, "chat.regenerate.failed");
    expect(state.helpers.handleError).toHaveBeenCalledWith(resendError, "chat.resend.failed");
    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalled();
  });

  it("marks persisted resend recovery failure as unsaved without adding a retry owner", async () => {
    const recoveryError = Object.assign(new Error("history recovery failed"), {
      name: "ChatSessionRevisionUnknownError",
    });
    const resendUserMessage = vi.fn().mockRejectedValue(recoveryError);
    const state = createState({
      session: { currentSessionId: buildSessionId("session-1"), isTempMode: false },
      chat: { actions: { resendUserMessage } },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    await act(async () => {
      await result.current.handleResendUserMessage(buildMessageId("msg-2"));
    });

    expect(state.session.saveStatusController.markUnsaved).toHaveBeenCalled();
    expect(state.helpers.handleError).toHaveBeenCalledWith(recoveryError, "chat.resend.failed");
  });

  it("detects branch navigator content and branch messages", () => {
    const rootMessage: Message = {
      id: buildMessageId("root-1"),
      role: "user",
      parts: [{ type: "text", text: "root" }],
      session_id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    };
    const branchA: Message = {
      id: buildMessageId("branch-a"),
      role: "assistant",
      parts: [{ type: "text", text: "a" }],
      session_id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      parent_chat_message_id: buildMessageId("root-1"),
      created_at: "2024-01-01T00:00:01Z",
    };
    const branchB: Message = {
      id: buildMessageId("branch-b"),
      role: "assistant",
      parts: [{ type: "text", text: "b" }],
      session_id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      parent_chat_message_id: buildMessageId("root-1"),
      created_at: "2024-01-01T00:00:02Z",
    };
    const rootNode: ChatTreeNode = { message: rootMessage, children: [] };
    const branchANode: ChatTreeNode = { message: branchA, children: [] };
    const branchBNode: ChatTreeNode = { message: branchB, children: [] };
    rootNode.children = [branchANode, branchBNode];
    const state = createState({
      chat: {
        data: {
          activeMessageId: buildMessageId("branch-a"),
          chatTree: {
            roots: [rootNode],
            nodeMap: new Map([
              [buildMessageId("root-1"), rootNode],
              [buildMessageId("branch-a"), branchANode],
              [buildMessageId("branch-b"), branchBNode],
            ]),
          },
        },
      },
    });
    const { result } = renderHook(() => useChatPageHandlers(state));

    expect(result.current.hasBranchNavigatorContent()).toBe(true);
    expect(result.current.hasBranchMessages()).toBe(true);
  });
});

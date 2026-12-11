import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId, buildSessionRevision, buildSettlementGeneration } from "@/test/utils/semantic-type-builders";
import { trustedWireModelId, type WireModelId } from "@/types/semantic-types.gen";
import type { ChatSaveStatusController } from "./chatSaveStatus";
import { REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { buildChatHistoryResponse, createTestQueryClient, createTestUserSetting } from "./useChatPageEffects.testUtils";
import { useChatSessionLifecycle } from "./useChatSessionLifecycle";

const { useChatPageEffectsMock, useAutoChatTitleGenerationMock, useTempSessionPersistenceMock } = vi.hoisted(() => ({
  useChatPageEffectsMock: vi.fn(),
  useAutoChatTitleGenerationMock: vi.fn(),
  useTempSessionPersistenceMock: vi.fn(),
}));

vi.mock("./useChatPageEffects", () => ({
  useChatPageEffects: useChatPageEffectsMock,
}));

vi.mock("@/features/chat/hooks/useAutoChatTitleGeneration", () => ({
  useAutoChatTitleGeneration: useAutoChatTitleGenerationMock,
}));

vi.mock("@/features/chat/sessions/useTempSessionPersistence", () => ({
  useTempSessionPersistence: useTempSessionPersistenceMock,
}));

vi.mock("@/features/chat/hooks/useTempChatWarning", () => ({
  useTempChatWarning: vi.fn(),
}));

const createMockSaveStatusController = (): ChatSaveStatusController => ({
  savingState: "idle",
  markSaving: vi.fn(),
  markSaved: vi.fn(),
  markUnsaved: vi.fn(),
  markError: vi.fn(),
  markOffline: vi.fn(),
  resetForBoundaryChange: vi.fn(),
});

describe("useChatSessionLifecycle", () => {
  it("passes workflow sync pending state through to useChatPageEffects", () => {
    useAutoChatTitleGenerationMock.mockReturnValue({
      triggerSavedSession: vi.fn(),
      triggerTempSession: vi.fn(),
      isGenerating: false,
      stop: vi.fn(),
    });
    useTempSessionPersistenceMock.mockReturnValue({
      saveTempChat: vi.fn(),
      isSavingTempChat: false,
    });

    renderHook(() =>
      useChatSessionLifecycle({
        sessionId: undefined,
        isTempMode: true,
        isWorkflowSyncPending: true,
        setting: createTestUserSetting({
          settings: { chat: { title_generation: { auto_title_generation_enabled: false } } },
        }),
        selectedModel: trustedWireModelId("model-1"),
        automationWorkflows: [],
        historyData: undefined,
        allMessages: [],
        activeBranchMessages: [],
        activeMessageId: null,
        runningModels: new Set<WireModelId>(),
        isLoading: false,
        error: null,
        historyError: null,
        loadChatHistory: vi.fn(),
        clearChat: vi.fn(),
        applyCanonicalMessage: vi.fn(),
        queryClient: createTestQueryClient(),
        navigate: vi.fn(),
        syncWithRunningModels: vi.fn(),
        notifyError: vi.fn(),
        onAutoSaveError: vi.fn(),
        setIsParametersSidebarOpen: vi.fn(),
        textareaRef: { current: null },
        setSelectedRole: vi.fn(),
        tempChatTitle: null,
        setTempChatTitle: vi.fn(),
        currentSessionId: undefined,
        setCurrentSessionId: vi.fn(),
        saveStatusController: createMockSaveStatusController(),
        appendActivityLog: vi.fn(),
        clearActivityLogs: vi.fn(),
        applySessionOpenedInteractions: vi.fn(),
        clearWorkflowInteractions: vi.fn(),
        clearError: vi.fn(),
        onNotification: vi.fn(),
        hasMessageEditDraftRef: { current: false },
      }),
    );

    expect(useChatPageEffectsMock).toHaveBeenCalledWith(
      expect.objectContaining({
        isWorkflowSyncPending: true,
      }),
    );
  });

  const buildDefaultParams = (): Parameters<typeof useChatSessionLifecycle>[0] => ({
    sessionId: undefined,
    isTempMode: false,
    isWorkflowSyncPending: false,
    setting: createTestUserSetting({
      settings: { chat: { title_generation: { auto_title_generation_enabled: false } } },
    }),
    selectedModel: trustedWireModelId("model-1"),
    automationWorkflows: [],
    historyData: undefined,
    allMessages: [],
    activeBranchMessages: [],
    activeMessageId: null,
    runningModels: new Set<WireModelId>(),
    isLoading: false,
    error: null,
    historyError: null,
    loadChatHistory: vi.fn(),
    clearChat: vi.fn(),
    applyCanonicalMessage: vi.fn(),
    queryClient: createTestQueryClient(),
    navigate: vi.fn(),
    syncWithRunningModels: vi.fn(),
    notifyError: vi.fn(),
    onAutoSaveError: vi.fn(),
    setIsParametersSidebarOpen: vi.fn(),
    textareaRef: { current: null },
    setSelectedRole: vi.fn(),
    tempChatTitle: null,
    setTempChatTitle: vi.fn(),
    currentSessionId: undefined,
    setCurrentSessionId: vi.fn(),
    saveStatusController: createMockSaveStatusController(),
    appendActivityLog: vi.fn(),
    clearActivityLogs: vi.fn(),
    applySessionOpenedInteractions: vi.fn(),
    clearWorkflowInteractions: vi.fn(),
    clearError: vi.fn(),
    onNotification: vi.fn(),
    hasMessageEditDraftRef: { current: false },
  });

  const setupMocks = () => {
    useAutoChatTitleGenerationMock.mockReturnValue({
      triggerSavedSession: vi.fn(),
      triggerTempSession: vi.fn(),
      isGenerating: false,
      stop: vi.fn(),
    });
    useTempSessionPersistenceMock.mockReturnValue({
      saveTempChat: vi.fn(),
      isSavingTempChat: false,
    });
  };

  it("focusTextarea focuses the textarea element when it exists", () => {
    setupMocks();
    const focusMock = vi.fn();
    const textareaRef = { current: Object.assign(document.createElement("textarea"), { focus: focusMock }) };

    const { result } = renderHook(() => useChatSessionLifecycle({ ...buildDefaultParams(), textareaRef }));

    act(() => {
      result.current.controls.focusTextarea();
    });

    expect(focusMock).toHaveBeenCalled();
  });

  it("focusTextarea does nothing when textarea ref is null", () => {
    setupMocks();
    const textareaRef = { current: null };

    const { result } = renderHook(() => useChatSessionLifecycle({ ...buildDefaultParams(), textareaRef }));

    expect(() => {
      act(() => {
        result.current.controls.focusTextarea();
      });
    }).not.toThrow();
  });

  it("toggleModelSelect invokes registered toggle function", () => {
    setupMocks();

    const { result } = renderHook(() => useChatSessionLifecycle(buildDefaultParams()));

    const toggleFn = vi.fn();
    act(() => {
      result.current.controls.registerModelSelectToggle(toggleFn);
    });

    act(() => {
      result.current.controls.toggleModelSelect();
    });

    expect(toggleFn).toHaveBeenCalled();
  });

  it("toggleModelSelect does nothing when no toggle registered", () => {
    setupMocks();

    const { result } = renderHook(() => useChatSessionLifecycle(buildDefaultParams()));

    expect(() => {
      act(() => {
        result.current.controls.toggleModelSelect();
      });
    }).not.toThrow();
  });

  it("toggleSendRole cycles through CHAT_ROLE_ORDER", () => {
    setupMocks();
    const setSelectedRole = vi.fn();

    const { result } = renderHook(() => useChatSessionLifecycle({ ...buildDefaultParams(), setSelectedRole }));

    act(() => {
      result.current.controls.toggleSendRole();
    });

    expect(setSelectedRole).toHaveBeenCalled();
    // Invoke the updater with "user" to verify it returns next role
    const updater = setSelectedRole.mock.calls[0]?.[0];
    if (typeof updater !== "function") throw new Error("setSelectedRole updater is missing");
    expect(updater("user")).toBe("user_no_generation");
    expect(updater("user_no_generation")).toBe("assistant");
    expect(updater("assistant")).toBe("system");
    expect(updater("system")).toBe("user");
  });

  it("onSessionCreated callback from useTempSessionPersistence sets current session id", () => {
    setupMocks();
    const setCurrentSessionId = vi.fn();

    renderHook(() => useChatSessionLifecycle({ ...buildDefaultParams(), setCurrentSessionId }));

    // Extract the onSessionCreated callback passed to useTempSessionPersistence
    const persistenceCall = useTempSessionPersistenceMock.mock.calls[0][0];
    act(() => {
      persistenceCall.onSessionCreated("new-session-id");
    });

    expect(setCurrentSessionId).toHaveBeenCalledWith("new-session-id");
  });

  it("returns saveTempChat and isSavingTempChat from useTempSessionPersistence", () => {
    const saveTempChat = vi.fn();
    setupMocks();
    useTempSessionPersistenceMock.mockReturnValue({
      saveTempChat,
      isSavingTempChat: true,
    });

    const { result } = renderHook(() => useChatSessionLifecycle(buildDefaultParams()));

    expect(result.current.saveTempChat).toBe(saveTempChat);
    expect(result.current.isSavingTempChat).toBe(true);
  });

  it("refetches the current session once when the pending identity is stale and keeps it pending", async () => {
    setupMocks();
    const sessionId = buildSessionId("lifecycle-stale");
    const queryClient = createTestQueryClient();
    const params = buildDefaultParams();
    params.sessionId = sessionId;
    params.currentSessionId = sessionId;
    params.queryClient = queryClient;
    params.historyData = buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(2) }, [], {
      settlement_generation: buildSettlementGeneration(2),
    });

    const { result } = renderHook(() => useChatSessionLifecycle(params));
    act(() => {
      result.current.pendingRemotePresentation.setPendingSnapshot({
        sessionId,
        identity: {
          session: sessionId,
          revision: buildSessionRevision(1),
          settlementGeneration: buildSettlementGeneration(1),
          selection: { kind: "empty" },
        },
        latestLeafId: null,
        provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
        displayHint: { kind: "generic" },
      });
    });

    let outcome: Awaited<ReturnType<typeof result.current.applyPendingRemoteChange>> | undefined;
    await act(async () => {
      outcome = await result.current.applyPendingRemoteChange();
    });

    expect(outcome).toEqual({ status: "stale" });
    expect(queryClient.refetchQueries).toHaveBeenCalledTimes(1);
    expect(result.current.pendingRemotePresentation.pendingSnapshot).not.toBeNull();
  });

  it("returns failed and keeps the pending snapshot when stale reconciliation fails", async () => {
    setupMocks();
    const sessionId = buildSessionId("lifecycle-reconcile-failure");
    const queryClient = createTestQueryClient();
    vi.mocked(queryClient.refetchQueries).mockRejectedValue(new Error("refetch failed"));
    const params = buildDefaultParams();
    params.sessionId = sessionId;
    params.currentSessionId = sessionId;
    params.queryClient = queryClient;
    params.historyData = buildChatHistoryResponse({ id: sessionId, revision: buildSessionRevision(2) }, [], {
      settlement_generation: buildSettlementGeneration(2),
    });

    const { result } = renderHook(() => useChatSessionLifecycle(params));
    act(() => {
      result.current.pendingRemotePresentation.setPendingSnapshot({
        sessionId,
        identity: {
          session: sessionId,
          revision: buildSessionRevision(1),
          settlementGeneration: buildSettlementGeneration(1),
          selection: { kind: "empty" },
        },
        latestLeafId: null,
        provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
        displayHint: { kind: "generic" },
      });
    });

    let outcome: Awaited<ReturnType<typeof result.current.applyPendingRemoteChange>> | undefined;
    await act(async () => {
      outcome = await result.current.applyPendingRemoteChange();
    });

    expect(outcome).toEqual({ status: "failed" });
    expect(queryClient.refetchQueries).toHaveBeenCalledTimes(1);
    expect(result.current.pendingRemotePresentation.pendingSnapshot).not.toBeNull();
  });
});

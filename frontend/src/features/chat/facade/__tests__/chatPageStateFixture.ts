import { QueryClient } from "@tanstack/react-query";
import type { TFunction } from "i18next";
import i18next from "i18next";
import { vi } from "vitest";
import type { useWorkflowManager } from "@/features/chat/automation/useWorkflowManager";
import { SESSION_MUTATION_AVAILABILITY } from "@/features/chat/sessions/chatSaveCoordinator";
import type { UserSetting } from "@/hooks/useUserSetting";
import { buildModelAnnotationKey, buildModelMatchKey, buildWireModelId } from "@/test/utils/semantic-type-builders";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import type { useChatPageState } from "../useChatPageState";

export type ChatPageStateFixture = ReturnType<typeof useChatPageState>;
export type ChatPageStateOverrides = {
  ui?: Partial<ChatPageStateFixture["ui"]>;
  session?: Partial<ChatPageStateFixture["session"]>;
  chat?: {
    data?: Partial<ChatPageStateFixture["chat"]["data"]>;
    actions?: Partial<ChatPageStateFixture["chat"]["actions"]>;
  };
  models?: Partial<ChatPageStateFixture["models"]>;
  params?: Partial<ChatPageStateFixture["params"]>;
  io?: Partial<ChatPageStateFixture["io"]>;
  meta?: Partial<ChatPageStateFixture["meta"]>;
  helpers?: Partial<ChatPageStateFixture["helpers"]>;
};

const modelFixture: ModelResponse = {
  id: buildWireModelId("fixture-model"),
  object: "model",
  created: 0,
  owned_by: "fixture",
  canonical_model_key: buildModelAnnotationKey("fixture-model"),
  model_match_key: buildModelMatchKey("fixture-model"),
  capabilities: { image_input: "unknown" },
};

const settingFixture: UserSetting = {
  ...USER_SETTING_DEFAULTS,
  temporary_attachment_retention_hours: 1,
};

const translationInstance = i18next.createInstance();
void translationInstance.init({ lng: "en", resources: { en: { translation: {} } } });
const translationFixture: TFunction = translationInstance.t;

export const createChatPageStateFixture = (): ChatPageStateFixture => ({
  ui: {
    memoEditorOpen: false,
    setMemoEditorOpen: vi.fn(),
    isParametersSidebarOpen: false,
    setIsParametersSidebarOpen: vi.fn(),
    isParametersSidebarPeekOpen: false,
    setIsParametersSidebarPeekOpen: vi.fn(),
    selectedRole: "user",
    setSelectedRole: vi.fn(),
    textareaRef: { current: null },
    registerScrollToLatest: vi.fn(),
    scrollToLatest: vi.fn(),
    registerRelativeNavigation: vi.fn(),
    registerMessageNavigationOpen: vi.fn(),
    openMessageNavigation: vi.fn(),
    registerMessageSearchOpen: vi.fn(),
    openMessageSearch: vi.fn(),
    registerModelSelectToggle: vi.fn(),
    onFollowStateChange: vi.fn(),
    visibleMessageRange: null,
    onVisibleMessageRangeChange: vi.fn(),
    onBranchNavigatorOpenChange: vi.fn(),
  },
  session: {
    sessionId: undefined,
    currentSessionId: undefined,
    isTempMode: false,
    tempChatTitle: null,
    setTempChatTitle: vi.fn(),
    savingState: "idle",
    saveStatusController: {
      savingState: "idle",
      markSaving: vi.fn(),
      markSaved: vi.fn(),
      markUnsaved: vi.fn(),
      markError: vi.fn(),
      markOffline: vi.fn(),
      resetForBoundaryChange: vi.fn(),
    },
    retryDirtySave: vi.fn(),
    pendingActiveMessageIdAfterDeleteRef: { current: undefined },
    saveTempChat: vi.fn(),
    isSavingTempChat: false,
    jumpToMessageId: null,
    clearJumpToMessageId: vi.fn(),
    departureCommand: undefined,
    applyPendingRemoteChange: vi.fn(),
    onMessageEditDraftStateChange: vi.fn(),
    mutationAvailability: SESSION_MUTATION_AVAILABILITY.AVAILABLE,
    mutationUnavailableReason: undefined,
    recoveryStatus: null,
    autoTitleGeneration: { isGenerating: false, stop: vi.fn() },
  },
  chat: {
    data: {
      messages: [],
      projectedAssistantEditContinuationMessageIds: new Set(),
      beginAssistantEditContinuationProjection: vi.fn(),
      clearAssistantEditContinuationProjection: vi.fn(),
      allMessages: [],
      chatTree: { roots: [], nodeMap: new Map() },
      generationFinalizedVersion: 0,
      activeMessageId: null,
      setActiveMessageId: vi.fn(),
      loadChatHistory: vi.fn(),
      isLoading: false,
      isGenerationPending: false,
      stopState: "idle",
      streamingMessageId: null,
      modelLoading: null,
      regeneratingMessageId: null,
      resendingMessageId: null,
      error: null,
    },
    actions: {
      sendMessage: vi.fn().mockResolvedValue({ admission: "admitted", status: "noop" }),
      saveDecisionPair: vi.fn().mockResolvedValue({ status: "saved" }),
      cancelSendPreparation: vi.fn().mockReturnValue(true),
      regenerateAssistantMessage: vi.fn(),
      continueAssistantMessage: vi.fn(),
      editMessage: vi.fn(),
      stopMessage: vi.fn(),
      clearChat: vi.fn(),
      removeMessage: vi.fn(),
      removeMessageWithSiblings: vi.fn(),
      updateMessageId: vi.fn(),
      resendUserMessage: vi.fn(),
    },
  },
  models: {
    availableModels: [modelFixture],
    decisionModels: [],
    sortedDecisionModels: [],
    selectedModel: trustedWireModelId("fixture-model"),
    isLoadingModels: false,
    selectModel: vi.fn(),
    runningModels: new Set(),
    lockedModels: new Set(),
    getModelState: vi.fn(() => ({
      isOn: false,
      isLocked: false,
      ownershipState: "unlocked" as const,
      isLoading: false,
      providerFailureState: null,
    })),
    toggleModelPower: vi.fn(),
    refreshModels: vi.fn(),
    acquireModelLease: vi.fn(),
    releaseCurrentTabModelLease: vi.fn(),
    releaseAllModelLeases: vi.fn().mockResolvedValue("released"),
    sortedModels: [modelFixture],
    modelState: {
      isOn: false,
      isLocked: false,
      ownershipState: "unlocked",
      isLoading: false,
      providerFailureState: null,
    },
    getModelPreference: vi.fn(() => null),
    modelLabelDefinitions: [],
    updateModelPreference: vi.fn(),
    reloadModelLabelDefinitions: vi.fn(),
    availability: "available",
    partialErrors: [],
    queryError: null,
    hasReceivedData: true,
  },
  params: {
    chatParams: {},
    modelCapabilities: undefined,
    reasoningEffortSelection: {
      override: null,
      setOverride: vi.fn(),
      isSupported: false,
      disabledReason: "unknown",
    },
    setReasoningEffortDefault: vi.fn(),
    generationParameters: {
      parameters: [],
      effectiveBase: {},
      setCustomValue: vi.fn(),
      resetToRecommended: vi.fn(),
      hasActiveOverride: vi.fn(() => false),
      activeOverrideCount: 0,
      historyMessageCount: null,
      setHistoryMessageCount: vi.fn(),
    },
    structuredOutput: {
      draft: { mode: "default", schemaText: "" },
      resolution: { status: "ok", responseFormat: null },
      isActive: false,
      setMode: vi.fn(),
      setSchemaText: vi.fn(),
    },
    workingPromptConfig: null,
    workflowManager: {
      workflows: [],
      invalidWorkflows: [],
      userId: null,
      isLoadingWorkflows: false,
      canManage: true,
      createManagedWorkflow: vi.fn(),
      updateManagedWorkflow: vi.fn(),
      deleteManagedWorkflow: vi.fn(),
      setManagedWorkflowEnabled: vi.fn(),
      getWorkflowRevision: vi.fn(() => null),
      reloadWorkflows: vi.fn(),
    } satisfies ReturnType<typeof useWorkflowManager>,
    runtimeWorkflows: [],
    workflowControls: {
      workflows: [],
      overrides: {},
      onSetEnabled: vi.fn(),
      onSetInput: vi.fn(),
      onReset: vi.fn(),
    },
    activityLogs: [],
    appendActivityLog: vi.fn(),
    workflowInteractions: [],
    clearActivityLogs: vi.fn(),
    clearWorkflowInteractions: vi.fn(),
    applySessionOpenedInteractions: vi.fn(),
    applyStreamFinishedInteractions: vi.fn(),
    applyUiActionInteractions: vi.fn(),
    onNotification: vi.fn(),
    fillComposerTextRef: { current: null },
  },
  io: {
    exportFormat: "json",
    exportScope: "full_tree",
    includeMedia: false,
    handleFormatChange: vi.fn(),
    handleScopeChange: vi.fn(),
    handleIncludeMediaChange: vi.fn(),
    exportChat: vi.fn(),
    isExporting: false,
    handleImportFromFile: vi.fn(),
    handleImportFromData: vi.fn(),
    isImporting: false,
  },
  meta: {
    historyData: undefined,
    sessionMeta: undefined,
    isLoadingHistory: false,
    historyIsFetching: false,
    setting: settingFixture,
    pendingRemotePresentation: {
      pendingSnapshot: null,
      setPendingSnapshot: vi.fn(),
      clearIfConverged: vi.fn(),
    },
    presentationStatus: "ready",
  },
  helpers: {
    handleError: vi.fn(),
    handleSuccess: vi.fn(),
    queryClient: new QueryClient(),
    navigate: vi.fn(),
    t: translationFixture,
    mergeChatParams: vi.fn(),
  },
});

export const applyChatPageStateOverrides = (
  state: ChatPageStateFixture,
  overrides: ChatPageStateOverrides,
): ChatPageStateFixture => {
  if (overrides.session) Object.assign(state.session, overrides.session);
  if (overrides.chat) {
    Object.assign(state.chat, overrides.chat);
    if (overrides.chat.data) Object.assign(state.chat.data, overrides.chat.data);
    if (overrides.chat.actions) Object.assign(state.chat.actions, overrides.chat.actions);
  }
  if (overrides.ui) Object.assign(state.ui, overrides.ui);
  if (overrides.models) Object.assign(state.models, overrides.models);
  if (overrides.params) Object.assign(state.params, overrides.params);
  if (overrides.io) Object.assign(state.io, overrides.io);
  if (overrides.meta) Object.assign(state.meta, overrides.meta);
  if (overrides.helpers) Object.assign(state.helpers, overrides.helpers);
  return state;
};

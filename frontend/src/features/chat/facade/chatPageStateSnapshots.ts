import type { MutableRefObject } from "react";
import type { useAutomationContext } from "@/features/chat/automation/hooks/useAutomationContext";
import type { useWorkflowSessionState } from "@/features/chat/automation/useWorkflowSessionState";
import type { useChatFacade as useChatFeatureFacade } from "@/features/chat/hooks";
import type { useReasoningEffortChatParams } from "@/features/chat/parameters/hooks/useReasoningEffortChatParams";
import type { useReasoningEffortDefault } from "@/features/chat/parameters/hooks/useReasoningEffortDefault";
import type { SessionDepartureCommand } from "@/features/chat/sessions/sessionDeparture";
import type { useSessionMutationAvailability } from "@/features/chat/sessions/useSessionMutationAvailability";
import type { useModelPreferences } from "@/hooks/useModelPreferences";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import type { RecoveryPresentationSnapshot } from "../sessions/runtimeReconciliationFacade";
import type { useChatModelsState } from "./useChatModelsState";
import type { useChatSessionLifecycle } from "./useChatSessionLifecycle";
import type { useChatUiState } from "./useChatUiState";
import type { useChatWorkflowState } from "./useChatWorkflowState";

type ChatModelsState = ReturnType<typeof useChatModelsState>;
type ModelPreferenceState = Pick<
  ReturnType<typeof useModelPreferences>,
  "getModelPreference" | "modelLabelDefinitions" | "updateModelPreference" | "reloadModelLabelDefinitions"
>;
type ChatUiState = ReturnType<typeof useChatUiState>;

export const buildChatUiStateSnapshot = (
  uiState: ChatUiState,
  registerModelSelectToggle: (toggle: () => void) => void,
) => ({
  memoEditorOpen: uiState.memoEditorOpen,
  setMemoEditorOpen: uiState.setMemoEditorOpen,
  isParametersSidebarOpen: uiState.isParametersSidebarOpen,
  setIsParametersSidebarOpen: uiState.setIsParametersSidebarOpen,
  isParametersSidebarPeekOpen: uiState.isParametersSidebarPeekOpen,
  setIsParametersSidebarPeekOpen: uiState.setIsParametersSidebarPeekOpen,
  selectedRole: uiState.selectedRole,
  setSelectedRole: uiState.setSelectedRole,
  textareaRef: uiState.textareaRef,
  registerScrollToLatest: uiState.registerScrollToLatest,
  scrollToLatest: uiState.scrollToLatest,
  registerRelativeNavigation: uiState.registerRelativeNavigation,
  registerMessageNavigationOpen: uiState.registerMessageNavigationOpen,
  openMessageNavigation: uiState.openMessageNavigation,
  registerMessageSearchOpen: uiState.registerMessageSearchOpen,
  openMessageSearch: uiState.openMessageSearch,
  registerModelSelectToggle,
  onFollowStateChange: uiState.onFollowStateChange,
  visibleMessageRange: uiState.visibleMessageRange,
  onVisibleMessageRangeChange: uiState.onVisibleMessageRangeChange,
  onBranchNavigatorOpenChange: uiState.onBranchNavigatorOpenChange,
});

type ChatSessionLifecycleResult = ReturnType<typeof useChatSessionLifecycle>;
type ChatFeatureFacadeResult = ReturnType<typeof useChatFeatureFacade>;

interface BuildChatSessionStateSnapshotParams {
  sessionId: Parameters<typeof useChatSessionLifecycle>[0]["sessionId"];
  currentSessionId: Parameters<typeof useChatSessionLifecycle>[0]["currentSessionId"];
  isTempMode: boolean;
  tempChatTitle: string | null;
  setTempChatTitle: (title: string | null) => void;
  saveStatusController: Parameters<typeof useChatSessionLifecycle>[0]["saveStatusController"];
  jumpToMessageId: MessageId | null;
  clearJumpToMessageId: () => void;
  departureCommand: SessionDepartureCommand | undefined;
  onMessageEditDraftStateChange: (hasMessageEditDraft: boolean) => void;
  mutationAvailability: ReturnType<typeof useSessionMutationAvailability>;
  mutationUnavailableReason: string | undefined;
  recoveryStatus: RecoveryPresentationSnapshot | null;
  autoTitleGeneration: ChatSessionLifecycleResult["autoTitleGeneration"];
  lifecycle: Pick<
    ChatSessionLifecycleResult,
    | "retryDirtySave"
    | "pendingActiveMessageIdAfterDelete"
    | "saveTempChat"
    | "isSavingTempChat"
    | "applyPendingRemoteChange"
  >;
}

export const buildChatSessionStateSnapshot = ({
  sessionId,
  currentSessionId,
  isTempMode,
  tempChatTitle,
  setTempChatTitle,
  saveStatusController,
  jumpToMessageId,
  clearJumpToMessageId,
  departureCommand,
  onMessageEditDraftStateChange,
  mutationAvailability,
  mutationUnavailableReason,
  recoveryStatus,
  autoTitleGeneration,
  lifecycle,
}: BuildChatSessionStateSnapshotParams) => ({
  sessionId,
  currentSessionId,
  isTempMode,
  tempChatTitle,
  setTempChatTitle,
  savingState: saveStatusController.savingState,
  saveStatusController,
  retryDirtySave: lifecycle.retryDirtySave,
  pendingActiveMessageIdAfterDelete: lifecycle.pendingActiveMessageIdAfterDelete,
  saveTempChat: lifecycle.saveTempChat,
  isSavingTempChat: lifecycle.isSavingTempChat,
  jumpToMessageId,
  clearJumpToMessageId,
  departureCommand,
  applyPendingRemoteChange: lifecycle.applyPendingRemoteChange,
  onMessageEditDraftStateChange,
  mutationAvailability,
  mutationUnavailableReason,
  recoveryStatus,
  autoTitleGeneration,
});

export const buildChatDataAndActionsSnapshot = (chat: ChatFeatureFacadeResult, allMessages: Message[]) => ({
  chatData: {
    messages: chat.messages,
    projectedAssistantEditContinuationMessageIds: chat.projectedAssistantEditContinuationMessageIds,
    beginAssistantEditContinuationProjection: chat.beginAssistantEditContinuationProjection,
    clearAssistantEditContinuationProjection: chat.clearAssistantEditContinuationProjection,
    allMessages,
    chatTree: chat.chatTree,
    generationFinalizedVersion: chat.generationFinalizedVersion ?? 0,
    activeMessageId: chat.activeMessageId,
    setActiveMessageId: chat.setActiveMessageId,
    loadChatHistory: chat.loadChatHistory,
    isLoading: chat.isLoading,
    modelLoading: chat.modelLoading,
    isGenerationPending: chat.isGenerationPending,
    stopState: chat.stopState,
    streamingMessageId: chat.streamingMessageId,
    regeneratingMessageId: chat.regeneratingMessageId,
    resendingMessageId: chat.resendingMessageId,
    error: chat.error,
  },
  chatActions: {
    sendMessage: chat.sendMessage,
    saveDecisionPair: chat.saveDecisionPair,
    cancelSendPreparation: chat.cancelSendPreparation,
    regenerateAssistantMessage: chat.regenerateAssistantMessage,
    continueAssistantMessage: chat.continueAssistantMessage,
    editMessage: chat.editMessage,
    stopMessage: chat.stopMessage,
    clearChat: chat.clearChat,
    removeMessage: chat.removeMessage,
    removeMessageWithSiblings: chat.removeMessageWithSiblings,
    updateMessageId: chat.updateMessageId,
    resendUserMessage: chat.resendUserMessage,
  },
});

type ChatWorkflowState = ReturnType<typeof useChatWorkflowState>;
type ReasoningEffortChatParams = ReturnType<typeof useReasoningEffortChatParams>;

interface BuildChatWorkflowParamsSnapshotParams {
  chatParams: ReasoningEffortChatParams["chatParams"];
  modelCapabilities: ReasoningEffortChatParams["modelCapabilities"];
  reasoningEffortSelection: ReasoningEffortChatParams["reasoningEffortSelection"];
  setReasoningEffortDefault: ReturnType<typeof useReasoningEffortDefault>;
  generationParameters: ReasoningEffortChatParams["generationParameters"];
  structuredOutput: ReasoningEffortChatParams["structuredOutput"];
  workingPromptConfig: ReasoningEffortChatParams["workingPromptConfig"];
  workflowManager: ReturnType<typeof useAutomationContext>["workflowManager"];
  workflowSession: ReturnType<typeof useWorkflowSessionState>;
  workflowState: Pick<
    ChatWorkflowState,
    | "activityLogs"
    | "appendActivityLog"
    | "workflowInteractions"
    | "clearActivityLogs"
    | "clearWorkflowInteractions"
    | "applySessionOpenedInteractions"
    | "applyStreamFinishedInteractions"
    | "applyUiActionInteractions"
    | "showWorkflowNotification"
  >;
  fillComposerTextRef: MutableRefObject<((text: string) => void) | null>;
}

export const buildChatWorkflowParamsSnapshot = ({
  chatParams,
  modelCapabilities,
  reasoningEffortSelection,
  setReasoningEffortDefault,
  generationParameters,
  structuredOutput,
  workingPromptConfig,
  workflowManager,
  workflowSession,
  workflowState,
  fillComposerTextRef,
}: BuildChatWorkflowParamsSnapshotParams) => ({
  chatParams,
  modelCapabilities,
  reasoningEffortSelection,
  setReasoningEffortDefault,
  generationParameters,
  structuredOutput,
  workingPromptConfig,
  workflowManager,
  runtimeWorkflows: workflowSession.runtimeWorkflows,
  workflowControls: {
    workflows: workflowManager.workflows,
    overrides: workflowSession.overrides,
    onSetEnabled: workflowSession.setEnabled,
    onSetInput: workflowSession.setInput,
    onReset: workflowSession.reset,
  },
  activityLogs: workflowState.activityLogs,
  appendActivityLog: workflowState.appendActivityLog,
  workflowInteractions: workflowState.workflowInteractions,
  clearActivityLogs: workflowState.clearActivityLogs,
  clearWorkflowInteractions: workflowState.clearWorkflowInteractions,
  applySessionOpenedInteractions: workflowState.applySessionOpenedInteractions,
  applyStreamFinishedInteractions: workflowState.applyStreamFinishedInteractions,
  applyUiActionInteractions: workflowState.applyUiActionInteractions,
  onNotification: workflowState.showWorkflowNotification,
  fillComposerTextRef,
});

export const buildChatModelStateSnapshot = (
  models: ChatModelsState,
  {
    getModelPreference,
    modelLabelDefinitions,
    updateModelPreference,
    reloadModelLabelDefinitions,
  }: ModelPreferenceState,
) => ({
  availableModels: models.availableModels,
  decisionModels: models.decisionModels,
  selectedModel: models.selectedModel,
  isLoadingModels: models.isLoadingModels,
  selectModel: models.selectModel,
  runningModels: models.runningModels,
  lockedModels: models.lockedModels,
  refreshModels: models.refreshModels,
  getModelState: models.getModelState,
  toggleModelPower: models.toggleModelPower,
  acquireModelLease: models.acquireModelLease,
  releaseCurrentTabModelLease: models.releaseCurrentTabModelLease,
  releaseAllModelLeases: models.releaseAllModelLeases,
  sortedModels: models.sortedModels,
  sortedDecisionModels: models.sortedDecisionModels,
  modelState: models.modelState,
  availability: models.availability,
  partialErrors: models.partialErrors,
  queryError: models.queryError,
  hasReceivedData: models.hasReceivedData,
  getModelPreference,
  modelLabelDefinitions,
  updateModelPreference,
  reloadModelLabelDefinitions,
});

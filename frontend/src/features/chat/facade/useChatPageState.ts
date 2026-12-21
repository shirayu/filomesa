import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import { useAutomationContext } from "@/features/chat/automation/hooks/useAutomationContext";
import { useWorkflowSessionState } from "@/features/chat/automation/useWorkflowSessionState";
import { useChatFacade as useChatFeatureFacade } from "@/features/chat/hooks";
import { createTemporaryChatImportDestination, useChatImport } from "@/features/chat/import-export/useChatImport";
import { useReasoningEffortChatParams } from "@/features/chat/parameters/hooks/useReasoningEffortChatParams";
import { useReasoningEffortDefault } from "@/features/chat/parameters/hooks/useReasoningEffortDefault";
import { SESSION_MUTATION_AVAILABILITY } from "@/features/chat/sessions/chatSaveCoordinator";
import { createLocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import { useChatHistory } from "@/features/chat/sessions/useChatHistory";
import { useChatSessionDeparture } from "@/features/chat/sessions/useChatSessionDeparture";
import { useChatSessionMeta } from "@/features/chat/sessions/useChatSessionMeta";
import { useChatUrlParams } from "@/features/chat/sessions/useChatUrlParams";
import { useChatUrlSync } from "@/features/chat/sessions/useChatUrlSync";
import { useSessionMutationAvailability } from "@/features/chat/sessions/useSessionMutationAvailability";
import { useSessionMutationRecoveryStatus } from "@/features/chat/sessions/useSessionMutationRecoveryStatus";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useModelPreferences } from "@/hooks/useModelPreferences";
import { parseMessageId } from "@/types/semantic-types.gen";
import {
  buildChatDataAndActionsSnapshot,
  buildChatModelStateSnapshot,
  buildChatSessionStateSnapshot,
  buildChatUiStateSnapshot,
  buildChatWorkflowParamsSnapshot,
} from "./chatPageStateSnapshots";
import { useChatSaveStatusController } from "./chatSaveStatus";
import { useChatAutoSaveError } from "./useChatAutoSaveError";
import { useChatComposerScope, useChatRouteSessionId } from "./useChatComposerScope";
import { useChatModelsState } from "./useChatModelsState";
import { useChatOperationFailureReporter } from "./useChatOperationFailureReporter";
import { useChatPageExportState } from "./useChatPageExportState";
import { useChatPageKeyboardShortcuts } from "./useChatPageKeyboardShortcuts";
import { useChatSessionLifecycle } from "./useChatSessionLifecycle";
import { useChatSessionSavedHandler } from "./useChatSessionSavedHandler";
import { useChatUiState } from "./useChatUiState";
import { useChatWorkflowDebugHandler } from "./useChatWorkflowDebugHandler";
import { useChatWorkflowState } from "./useChatWorkflowState";
import { useStopSaveStatus } from "./useStopPersistedActionSaveStatus";
export const useChatPageState = () => {
  const sessionId = useChatRouteSessionId();
  const navigate = useNavigate();
  const { params: chatUrlParams, mergeChatParams, clearChatParams } = useChatUrlParams();
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const localStreamLifecycle = useMemo(() => createLocalStreamLifecycle(), []);
  const isTempMode = chatUrlParams.temp === true && !sessionId;
  const composerScope = useChatComposerScope(sessionId, isTempMode);
  const mutationAvailability = useSessionMutationAvailability(isTempMode ? undefined : sessionId);
  const recoveryStatus = useSessionMutationRecoveryStatus(isTempMode ? undefined : sessionId);
  const mutationUnavailableReason =
    mutationAvailability === SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED
      ? t("chat.remoteChange.canonicalUpdateRequired")
      : undefined;
  const uiState = useChatUiState();
  const {
    setIsParametersSidebarOpen,
    setSelectedRole,
    textareaRef,
    scrollToLatest,
    jumpToPreviousMessage,
    jumpToNextMessage,
    openMessageNavigation,
    openMessageSearch,
    isFollowingRef,
  } = uiState;
  const [currentSessionId, setCurrentSessionId] = useState<typeof sessionId>(sessionId);
  const [tempChatTitle, setTempChatTitle] = useState<string | null>(null);
  const { departureCommand, onSessionGone, registerClearChat } = useChatSessionDeparture(
    currentSessionId,
    setCurrentSessionId,
  );
  const saveStatusController = useChatSaveStatusController();
  const applyStopPersistedActionOutcome = useStopSaveStatus(isTempMode, currentSessionId, saveStatusController);
  const { handleError, handleSuccess } = useApiErrorHandler("chat");
  const reportAutoSaveError = useChatAutoSaveError(handleError, t);
  const modelsState = useChatModelsState();
  const { availableModels, selectedModel, isLoadingModels, selectModel, runningModels, syncWithRunningModels } =
    modelsState;
  const { workflowManager } = useAutomationContext();
  const workflowSession = useWorkflowSessionState(composerScope.sessionScopeKey, workflowManager.workflows);
  const {
    chatParams,
    workingPromptConfig,
    modelCapabilities,
    reasoningEffortSelection,
    setting,
    generationParameters,
    structuredOutput,
  } = useReasoningEffortChatParams(availableModels, selectedModel, composerScope.sessionScopeKey);
  const setReasoningEffortDefault = useReasoningEffortDefault();
  const workflowState = useChatWorkflowState();
  const {
    appendActivityLog,
    clearActivityLogs,
    clearWorkflowInteractions,
    applySessionOpenedInteractions,
    applyStreamFinishedInteractions,
    showWorkflowNotification,
  } = workflowState;
  const fillComposerTextRef = useRef<((text: string) => void) | null>(null);
  const hasMessageEditDraftRef = useRef(false);
  const onMessageEditDraftStateChange = useCallback((hasMessageEditDraft: boolean) => {
    hasMessageEditDraftRef.current = hasMessageEditDraft;
  }, []);
  const chatExportState = useChatPageExportState();
  const {
    data: historyData,
    isLoading: isLoadingHistory,
    isFetching: historyIsFetching,
    error: historyError,
  } = useChatHistory(isTempMode ? null : sessionId || null, onSessionGone);
  const { data: sessionMeta } = useChatSessionMeta(isTempMode ? undefined : sessionId, onSessionGone);
  const { getModelPreference, modelLabelDefinitions, updateModelPreference, reloadModelLabelDefinitions } =
    useModelPreferences();
  const onSessionSaved = useChatSessionSavedHandler({
    currentSessionId,
    navigate,
    onSessionPromoted: composerScope.markSessionPromoted,
    queryClient,
    setCurrentSessionId,
  });
  const handleWorkflowDebug = useChatWorkflowDebugHandler({
    appendActivityLog,
    isTempMode,
    currentSessionId,
    autoSaveEnabled: setting.settings.chat.auto_save_workflow_execution_history_enabled ?? false,
    onAutoSaveError: handleError,
  });
  const chatFeature = useChatFeatureFacade({
    selectedModel,
    chatParams,
    modelCapabilities,
    chatPromptConfig: workingPromptConfig,
    automationWorkflows: workflowSession.runtimeWorkflows,
    onWorkflowDebug: handleWorkflowDebug,
    onNotification: showWorkflowNotification,
    onStreamFinished: ({ interactionStates, composerActions }) => {
      applyStreamFinishedInteractions(interactionStates ?? []);
      const lastComposerAction = composerActions.at(-1);
      if (lastComposerAction) fillComposerTextRef.current?.(lastComposerAction.text);
    },
    onSessionSaved,
    onStopPersistedActionOutcome: applyStopPersistedActionOutcome,
    onSessionGone,
    isTempMode,
    currentSessionId,
    queryClient,
    localStreamLifecycle,
    runWithModelLease: modelsState.runWithModelLease,
  });
  registerClearChat(chatFeature.clearChat);
  const { handleImportFromFile, handleImportFromData, isImporting } = useChatImport(handleSuccess, handleError, {
    destination: isTempMode
      ? createTemporaryChatImportDestination(chatFeature.loadMessages, setTempChatTitle)
      : { kind: "saved" },
  });
  const allMessages = chatFeature.allMessages ?? chatFeature.messages;
  const activeBranchMessages = chatFeature.messages;
  const generationFinalizedVersion = chatFeature.generationFinalizedVersion ?? 0;
  const { isWorkflowSyncPending } = useChatUrlSync({
    availableModels,
    isLoadingModels,
    selectedModel,
    selectModel,
    defaultModel: setting.settings.model_runtime.default_model,
    workflows: workflowManager.workflows,
    isLoadingWorkflows: workflowManager.isLoadingWorkflows,
    setWorkflowEnabled: workflowManager.setManagedWorkflowEnabled,
  });
  const {
    controls,
    saveTempChat,
    isSavingTempChat,
    pendingActiveMessageIdAfterDelete,
    retryDirtySave,
    pendingRemotePresentation,
    applyPendingRemoteChange,
    presentationStatus,
    autoTitleGeneration,
  } = useChatSessionLifecycle({
    sessionId,
    isTempMode,
    isWorkflowSyncPending,
    setting,
    selectedModel,
    modelCapabilities,
    automationWorkflows: workflowSession.runtimeWorkflows,
    historyData,
    allMessages,
    activeBranchMessages,
    activeMessageId: chatFeature.activeMessageId,
    generationFinalizedVersion,
    runningModels,
    isLoading: chatFeature.isLoading,
    error: chatFeature.error,
    historyError,
    loadChatHistory: chatFeature.loadChatHistory,
    clearChat: chatFeature.clearChat,
    applyCanonicalMessage: chatFeature.applyCanonicalMessage,
    queryClient,
    navigate,
    syncWithRunningModels,
    notifyError: useChatOperationFailureReporter(),
    onAutoSaveError: reportAutoSaveError,
    setIsParametersSidebarOpen,
    textareaRef,
    setSelectedRole,
    tempChatTitle,
    setTempChatTitle,
    currentSessionId,
    setCurrentSessionId,
    onSessionPromoted: composerScope.markSessionPromoted,
    saveStatusController,
    appendActivityLog,
    clearActivityLogs,
    applySessionOpenedInteractions,
    clearWorkflowInteractions,
    clearError: chatFeature.clearError,
    onNotification: showWorkflowNotification,
    isFollowingRef,
    hasMessageEditDraftRef,
    localStreamLifecycle,
  });
  useChatPageKeyboardShortcuts({
    controls,
    isLoading: chatFeature.isLoading,
    stopMessage: chatFeature.stopMessage,
    scrollToLatest,
    jumpToPreviousMessage,
    jumpToNextMessage,
    openMessageNavigation,
    openMessageSearch,
  });
  const uiStateSnapshot = buildChatUiStateSnapshot(uiState, controls.registerModelSelectToggle);
  const sessionState = buildChatSessionStateSnapshot({
    sessionId,
    currentSessionId,
    isTempMode,
    tempChatTitle,
    setTempChatTitle,
    saveStatusController,
    jumpToMessageId: chatUrlParams.messageId ? parseMessageId(chatUrlParams.messageId) : null,
    clearJumpToMessageId: () => clearChatParams(["messageId"]),
    departureCommand,
    onMessageEditDraftStateChange,
    mutationAvailability,
    mutationUnavailableReason,
    recoveryStatus,
    autoTitleGeneration,
    lifecycle: {
      retryDirtySave,
      pendingActiveMessageIdAfterDelete,
      saveTempChat,
      isSavingTempChat,
      applyPendingRemoteChange,
    },
  });
  const { chatData, chatActions } = buildChatDataAndActionsSnapshot(chatFeature, allMessages);
  const modelStateSnapshot = buildChatModelStateSnapshot(modelsState, {
    getModelPreference,
    modelLabelDefinitions,
    updateModelPreference,
    reloadModelLabelDefinitions,
  });
  return {
    ui: uiStateSnapshot,
    session: sessionState,
    chat: { data: chatData, actions: chatActions },
    models: modelStateSnapshot,
    params: buildChatWorkflowParamsSnapshot({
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
    }),
    io: {
      ...chatExportState,
      handleImportFromFile,
      handleImportFromData,
      isImporting,
    },
    meta: {
      historyData,
      sessionMeta,
      isLoadingHistory,
      historyIsFetching,
      setting,
      pendingRemotePresentation,
      presentationStatus,
    },
    helpers: { handleError, handleSuccess, queryClient, navigate, t, mergeChatParams },
  };
};

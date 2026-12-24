import type { QueryClient } from "@tanstack/react-query";
import { type Dispatch, type RefObject, type SetStateAction, useCallback, useMemo, useRef } from "react";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { SessionOpenedAutomationResult } from "@/features/chat/automation/runtime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { useAutoChatTitleGeneration } from "@/features/chat/hooks/useAutoChatTitleGeneration";
import { useTempChatWarning } from "@/features/chat/hooks/useTempChatWarning";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createLocalStreamLifecycle, type LocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import { useTempSessionPersistence } from "@/features/chat/sessions/useTempSessionPersistence";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import type { ChatAuthoringMode } from "@/features/chat/shared/roles";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ModelCapabilities } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { ChatBoundaryKey, MessageId, SessionId, WireModelId } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "../sessions/chatHistoryQueryTypes";
import type { ChatSaveStatusController } from "./chatSaveStatus";
import { type UseChatPageEffectsParams, useChatPageEffects } from "./useChatPageEffects";
import { createSessionIdentityState, type SessionIdentityState } from "./useChatPageEffects.helpers";
import { useChatPendingRemotePresentation } from "./useChatPendingRemotePresentation";
import { useChatSessionHistoryPresentationState } from "./useChatSessionHistoryPresentationState";
import { useSessionControls } from "./useChatSessionLifecycle.controls";
import { useChatSessionPresentationStatus } from "./useChatSessionLifecycle.presentationStatus";
import { reconcilePendingRemotePresentation } from "./useChatSessionLifecycle.remotePresentation";
import type { UseChatSessionLifecycleResult } from "./useChatSessionLifecycle.types";

interface UseChatSessionLifecycleParams {
  sessionId?: SessionId;
  isTempMode: boolean;
  isWorkflowSyncPending: boolean;
  setting: UseChatPageEffectsParams["setting"];
  selectedModel: WireModelId | null;
  modelCapabilities?: ModelCapabilities;
  automationWorkflows: readonly WorkflowDefinition[];
  historyData: ChatHistoryResponse | undefined;
  allMessages: Message[];
  activeBranchMessages: Message[];
  activeMessageId: MessageId | null;
  generationFinalizedVersion?: number;
  runningModels: Set<WireModelId>;
  isLoading: boolean;
  error: OperationError | null;
  historyError: unknown;
  loadChatHistory: UseChatPageEffectsParams["loadChatHistory"];
  clearChat: UseChatPageEffectsParams["clearChat"];
  applyCanonicalMessage: UseChatPageEffectsParams["applyCanonicalMessage"];
  queryClient: QueryClient;
  navigate: UseChatPageEffectsParams["navigate"];
  syncWithRunningModels: UseChatPageEffectsParams["syncWithRunningModels"];
  notifyError: UseChatPageEffectsParams["notifyError"];
  onAutoSaveError: UseChatPageEffectsParams["onAutoSaveError"];
  setIsParametersSidebarOpen: UseChatPageEffectsParams["setIsParametersSidebarOpen"];
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  setSelectedRole: Dispatch<SetStateAction<ChatAuthoringMode>>;
  tempChatTitle: string | null;
  setTempChatTitle: (title: string | null) => void;
  currentSessionId: SessionId | undefined;
  setCurrentSessionId: (id: SessionId | undefined) => void;
  onSessionPromoted?: (id: SessionId) => void;
  saveStatusController: ChatSaveStatusController;
  appendActivityLog: (entry: ActivityLogEntry) => void;
  clearActivityLogs: () => void;
  applySessionOpenedInteractions: (result: SessionOpenedAutomationResult) => void;
  clearWorkflowInteractions: () => void;
  clearError: () => void;
  onNotification: (notification: NotifyUserDescriptor) => void;
  isFollowingRef?: RefObject<boolean>;
  hasMessageEditDraftRef: RefObject<boolean>;
  localStreamLifecycle?: LocalStreamLifecycle;
}

export const useChatSessionLifecycle = (params: UseChatSessionLifecycleParams): UseChatSessionLifecycleResult => {
  const {
    sessionId,
    isTempMode,
    isWorkflowSyncPending,
    setting,
    selectedModel,
    modelCapabilities,
    automationWorkflows,
    historyData,
    allMessages,
    activeBranchMessages,
    activeMessageId,
    generationFinalizedVersion = 0,
    runningModels,
    isLoading,
    error,
    historyError,
    loadChatHistory,
    clearChat,
    applyCanonicalMessage,
    queryClient,
    navigate,
    syncWithRunningModels,
    notifyError,
    onAutoSaveError,
    setIsParametersSidebarOpen,
    textareaRef,
    setSelectedRole,
    tempChatTitle,
    setTempChatTitle,
    currentSessionId,
    setCurrentSessionId,
    onSessionPromoted,
    saveStatusController,
    appendActivityLog,
    clearActivityLogs,
    applySessionOpenedInteractions,
    clearWorkflowInteractions,
    clearError,
    onNotification,
    isFollowingRef,
    hasMessageEditDraftRef,
    localStreamLifecycle: providedLocalStreamLifecycle,
  } = params;
  const localStreamLifecycle = useMemo(
    () => providedLocalStreamLifecycle ?? createLocalStreamLifecycle(),
    [providedLocalStreamLifecycle],
  );
  const pendingRemotePresentation = useChatPendingRemotePresentation({ sessionId: currentSessionId });
  const presentationState = useChatSessionHistoryPresentationState();
  const sessionIdentityStateRef = useRef<SessionIdentityState>(createSessionIdentityState(sessionId));
  const pendingActiveMessageIdAfterDeleteRef = useRef<MessageId | null | undefined>(null);
  const preservedActiveMessageIdRef = useRef<MessageId | null | undefined>(null);
  const dirtySaveBoundaryKeyRef = useRef<ChatBoundaryKey | null>(null);
  const dirtySaveRetryRef = useRef<(() => void) | null>(null);
  const {
    triggerSavedSession,
    triggerTempSession,
    isGenerating: isAutoTitleGenerating,
    stop: stopAutoTitleGeneration,
  } = useAutoChatTitleGeneration({
    messages: activeBranchMessages,
    isLoading,
    setting: setting.settings?.chat?.title_generation ?? USER_SETTING_DEFAULTS.settings.chat.title_generation,
    selectedModel,
    modelCapabilities,
    automationWorkflows,
    isTempMode,
    tempTitle: tempChatTitle,
    setTempTitle: setTempChatTitle,
    sessionId: currentSessionId,
    sessionTitle: historyData?.session?.title,
  });
  const autoTitleGeneration = useMemo(
    () => ({ isGenerating: isAutoTitleGenerating, stop: stopAutoTitleGeneration }),
    [isAutoTitleGenerating, stopAutoTitleGeneration],
  );
  const { saveTempChat, isSavingTempChat } = useTempSessionPersistence({
    isTempMode,
    messages: allMessages,
    tempTitle: tempChatTitle,
    onSessionCreated: (newSessionId) => setCurrentSessionId(newSessionId),
  });

  const hasLocalMessages = useMemo(
    () => allMessages.some((message) => extractDisplayText(message).trim().length > 0),
    [allMessages],
  );
  useTempChatWarning(isTempMode && hasLocalMessages);

  const { focusTextarea, toggleModelSelect, registerModelSelectToggle, toggleSendRole } = useSessionControls(
    textareaRef,
    setSelectedRole,
  );
  const retryDirtySave = useCallback(() => {
    dirtySaveRetryRef.current?.();
  }, []);

  const registerDirtySaveRetry = useCallback((retry: (() => void) | null) => {
    dirtySaveRetryRef.current = retry;
  }, []);

  useChatPageEffects({
    sessionId,
    workflows: automationWorkflows,
    isWorkflowSyncPending,
    historyData,
    clearChat,
    setCurrentSessionId,
    onSessionPromoted,
    setTempChatTitle,
    applySessionOpenedInteractions,
    clearWorkflowInteractions,
    loadChatHistory,
    pendingActiveMessageIdAfterDeleteRef,
    preservedActiveMessageIdRef,
    isLoading,
    isTempMode,
    allMessages,
    activeMessageId,
    generationFinalizedVersion,
    applyCanonicalMessage,
    queryClient,
    navigate,
    setting,
    triggerSavedSession,
    triggerTempSession,
    saveStatusController,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
    registerDirtySaveRetry,
    onAutoSaveError,
    currentSessionId,
    selectedModel,
    syncWithRunningModels,
    runningModels,
    error,
    notifyError,
    setIsParametersSidebarOpen,
    appendActivityLog,
    clearActivityLogs,
    clearError,
    onNotification,
    isFollowingRef,
    pendingRemotePresentation,
    lastAppliedSettlementGenerationRef: presentationState.lastAppliedSettlementGenerationRef,
    justFinishedAwaitingReconciliationRef: presentationState.justFinishedAwaitingReconciliationRef,
    lastSyncedSessionKeyRef: presentationState.lastSyncedSessionKeyRef,
    onSessionHistorySyncMarkChange: presentationState.onSessionHistorySyncMarkChange,
    crossTabSessionChangeHintsRef: presentationState.crossTabSessionChangeHintsRef,
    sessionIdentityStateRef,
    localStreamLifecycle,
  });
  const presentationStatus = useChatSessionPresentationStatus({
    sessionId,
    isTempMode,
    historyData,
    historyError,
    syncMarkSnapshot: presentationState.appliedSyncMark,
    sessionIdentityStateRef,
  });

  const applyPendingRemoteChange = useCallback(
    () =>
      reconcilePendingRemotePresentation({
        pendingSnapshot: pendingRemotePresentation.pendingSnapshot,
        currentSessionId,
        historyData,
        activeMessageId,
        visibleMessages: allMessages,
        isFollowing: isFollowingRef?.current ?? true,
        isStreaming: isLoading,
        boundaryKey: createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId }),
        dirtySaveBoundaryKeyRef,
        hasMessageEditDraftRef,
        justFinishedAwaitingReconciliationRef: presentationState.justFinishedAwaitingReconciliationRef,
        lastAppliedSettlementGenerationRef: presentationState.lastAppliedSettlementGenerationRef,
        lastSyncedSessionKeyRef: presentationState.lastSyncedSessionKeyRef,
        onSessionHistorySyncMarkChange: presentationState.onSessionHistorySyncMarkChange,
        crossTabSessionChangeHintsRef: presentationState.crossTabSessionChangeHintsRef,
        loadChatHistory,
        clearIfConverged: pendingRemotePresentation.clearIfConverged,
        queryClient,
      }),
    [
      activeMessageId,
      allMessages,
      currentSessionId,
      hasMessageEditDraftRef,
      historyData,
      isFollowingRef,
      isLoading,
      isTempMode,
      loadChatHistory,
      pendingRemotePresentation,
      queryClient,
      presentationState,
    ],
  );

  return {
    controls: {
      focusTextarea,
      toggleModelSelect,
      registerModelSelectToggle,
      toggleSendRole,
    },
    saveTempChat,
    isSavingTempChat,
    pendingActiveMessageIdAfterDeleteRef,
    retryDirtySave,
    dirtySaveBoundaryKeyRef,
    pendingRemotePresentation,
    applyPendingRemoteChange,
    presentationStatus,
    autoTitleGeneration,
  };
};

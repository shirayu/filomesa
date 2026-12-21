import type { QueryClient } from "@tanstack/react-query";
import { startTransition, useCallback, useEffect, useMemo, useRef } from "react";
import type { useNavigate } from "react-router";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { SessionOpenedAutomationResult } from "@/features/chat/automation/runtime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { ChatMessageResponse, UserSettingResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type {
  ChatBoundaryKey,
  MessageId,
  SessionId,
  SettlementGeneration,
  WireModelId,
} from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "../sessions/chatHistoryQueryTypes";
import { createLocalStreamLifecycle, type LocalStreamLifecycle } from "../sessions/localStreamLifecycle";
import { useChatCrossTabSessionSync } from "../sessions/useChatCrossTabSessionSync";
import type { ChatSaveStatusController } from "./chatSaveStatus";
import { useAutoSaveEffect } from "./useChatPageEffects.autoSave";
import { useErrorLoggingEffect } from "./useChatPageEffects.errorLog";
import { createSessionIdentityState, type SessionIdentityState } from "./useChatPageEffects.helpers";
import { useSessionHistoryEffect } from "./useChatPageEffects.session";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import type { SessionHistorySyncMarkChangeHandler } from "./useChatPageEffects.sessionHistory.syncMark";
import { useResponsiveSidebarEffect } from "./useChatPageEffects.sidebar";
import { useTitleGenerationEffect } from "./useChatPageEffects.titleGen";
import { useVisibleHistoryRecoveryEffect } from "./useChatPageEffects.visibleRecovery";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";

export interface UseChatPageEffectsParams {
  sessionId: SessionId | undefined;
  workflows: readonly WorkflowDefinition[];
  isWorkflowSyncPending: boolean;
  historyData: ChatHistoryResponse | undefined;
  clearChat: () => void;
  setCurrentSessionId: (id: SessionId | undefined) => void;
  onSessionPromoted?: (id: SessionId) => void;
  setTempChatTitle: (title: string | null) => void;
  applySessionOpenedInteractions: (result: SessionOpenedAutomationResult) => void;
  clearWorkflowInteractions: () => void;
  loadChatHistory: (messages: ChatMessageResponse[], activeId?: MessageId | null) => void;
  pendingActiveMessageIdAfterDelete: React.RefObject<MessageId | null | undefined>;
  preservedActiveMessageId: React.RefObject<MessageId | null | undefined>;
  isLoading: boolean;
  isTempMode: boolean;
  allMessages: Message[];
  activeMessageId: MessageId | null;
  generationFinalizedVersion?: number;
  applyCanonicalMessage: (optimisticId: MessageId, message: ChatMessageResponse) => void;
  queryClient: QueryClient;
  navigate: ReturnType<typeof useNavigate>;
  setting: UserSettingResponse;
  triggerSavedSession: (sessionId: SessionId, messages?: Message[]) => Promise<void>;
  triggerTempSession: () => void;
  saveStatusController: ChatSaveStatusController;
  dirtySaveBoundaryKeyRef?: React.RefObject<ChatBoundaryKey | null>;
  hasMessageEditDraftRef?: React.RefObject<boolean>;
  registerDirtySaveRetry?: (retry: (() => void) | null) => void;
  onAutoSaveError: (error: unknown) => void;
  currentSessionId: SessionId | undefined;
  selectedModel: WireModelId | null;
  syncWithRunningModels: (models: Set<WireModelId>) => void;
  runningModels: Set<WireModelId>;
  error: OperationError | null;
  notifyError: (error: OperationError) => void;
  setIsParametersSidebarOpen: (value: boolean) => void;
  appendActivityLog: (entry: ActivityLogEntry) => void;
  clearActivityLogs: () => void;
  clearError: () => void;
  onNotification: (notification: NotifyUserDescriptor) => void;
  isFollowingRef?: React.RefObject<boolean>;
  pendingRemotePresentation?: ChatPendingRemotePresentationState;
  lastAppliedSettlementGenerationRef?: React.RefObject<SettlementGeneration | null>;
  justFinishedAwaitingReconciliationRef?: React.RefObject<boolean>;
  lastSyncedSessionKeyRef?: React.RefObject<SessionHistorySyncMark | null>;
  onSessionHistorySyncMarkChange?: SessionHistorySyncMarkChangeHandler;
  crossTabSessionChangeHintsRef?: React.RefObject<Map<SessionId, ChatSessionChangedMutation>>;
  sessionIdentityStateRef?: React.RefObject<SessionIdentityState>;
  localStreamLifecycle?: LocalStreamLifecycle;
}

export const useChatPageEffects = (params: UseChatPageEffectsParams) => {
  const {
    sessionId,
    workflows,
    isWorkflowSyncPending,
    historyData,
    clearChat,
    setCurrentSessionId,
    onSessionPromoted,
    setTempChatTitle,
    applySessionOpenedInteractions,
    appendActivityLog,
    clearWorkflowInteractions,
    loadChatHistory,
    pendingActiveMessageIdAfterDelete,
    preservedActiveMessageId,
    isLoading,
    isTempMode,
    allMessages,
    activeMessageId,
    generationFinalizedVersion = 0,
    applyCanonicalMessage,
    queryClient,
    navigate,
    setting,
    triggerSavedSession,
    triggerTempSession,
    saveStatusController,
    dirtySaveBoundaryKeyRef: providedDirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
    registerDirtySaveRetry = () => undefined,
    onAutoSaveError,
    currentSessionId,
    selectedModel,
    syncWithRunningModels,
    runningModels,
    error,
    notifyError,
    setIsParametersSidebarOpen,
    clearActivityLogs,
    clearError,
    onNotification,
    isFollowingRef,
    pendingRemotePresentation,
    lastAppliedSettlementGenerationRef,
    justFinishedAwaitingReconciliationRef,
    lastSyncedSessionKeyRef,
    onSessionHistorySyncMarkChange,
    crossTabSessionChangeHintsRef,
    sessionIdentityStateRef: providedSessionIdentityStateRef,
    localStreamLifecycle: providedLocalStreamLifecycle,
  } = params;
  const localStreamLifecycle = useMemo(
    () => providedLocalStreamLifecycle ?? createLocalStreamLifecycle(),
    [providedLocalStreamLifecycle],
  );

  // Refs shared across effects
  const loggedErrorRef = useRef<OperationError | null>(null);
  const localSessionIdentityStateRef = useRef<SessionIdentityState>(createSessionIdentityState(sessionId));
  const sessionIdentityStateRef = providedSessionIdentityStateRef ?? localSessionIdentityStateRef;
  const clearActivityLogsRef = useRef(clearActivityLogs);
  clearActivityLogsRef.current = clearActivityLogs;
  const clearErrorRef = useRef(clearError);
  clearErrorRef.current = clearError;
  const clearWorkflowInteractionsRef = useRef(clearWorkflowInteractions);
  clearWorkflowInteractionsRef.current = clearWorkflowInteractions;
  const fallbackDirtySaveBoundaryKeyRef = useRef<ChatBoundaryKey | null>(null);
  const dirtySaveBoundaryKeyRef = providedDirtySaveBoundaryKeyRef ?? fallbackDirtySaveBoundaryKeyRef;

  // Sync model state with running models
  useEffect(() => {
    startTransition(() => {
      syncWithRunningModels(runningModels);
    });
  }, [runningModels, syncWithRunningModels]);

  const shouldPreserveDirtySaveState = useCallback(
    (boundaryKey: ChatBoundaryKey) => dirtySaveBoundaryKeyRef.current === boundaryKey,
    [dirtySaveBoundaryKeyRef],
  );

  const crossTabSessionChangeHints = useChatCrossTabSessionSync({
    queryClient,
    currentSessionId,
    isStreaming: isLoading,
    navigate,
    setCurrentSessionId,
    clearChat,
    crossTabSessionChangeHintsRef,
  });

  useVisibleHistoryRecoveryEffect({
    sessionId,
    currentSessionId,
    isTempMode,
    queryClient,
    isStreaming: isLoading,
    lastAppliedSettlementGenerationRef,
    localStreamLifecycle,
  });

  useSessionHistoryEffect({
    sessionId,
    isTempMode,
    isLoading,
    historyData,
    workflows,
    isWorkflowSyncPending,
    clearChat,
    setCurrentSessionId,
    setTempChatTitle,
    applySessionOpenedInteractions,
    appendActivityLog,
    loadChatHistory,
    pendingActiveMessageIdAfterDelete,
    preservedActiveMessageId,
    sessionIdentityStateRef,
    clearActivityLogsRef,
    clearErrorRef,
    clearWorkflowInteractionsRef,
    loggedErrorRef,
    notifyError,
    onNotification,
    shouldPreserveDirtySaveState,
    crossTabSessionChangeHints,
    visibleMessages: allMessages,
    activeMessageId,
    isFollowingRef,
    pendingRemotePresentation,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
    lastAppliedSettlementGenerationRef,
    justFinishedAwaitingReconciliationRef,
    lastSyncedSessionKeyRef,
    onSessionHistorySyncMarkChange,
  });

  useErrorLoggingEffect({ error, notifyError, appendActivityLog, loggedErrorRef });

  useAutoSaveEffect({
    isTempMode,
    allMessages,
    activeMessageId,
    generationFinalizedVersion,
    currentSessionId,
    selectedModel,
    setting,
    preservedActiveMessageId,
    saveStatusController,
    setCurrentSessionId,
    onSessionPromoted,
    applyCanonicalMessage,
    navigate,
    queryClient,
    triggerSavedSession,
    dirtySaveBoundaryKeyRef,
    registerDirtySaveRetry,
    onAutoSaveError,
  });

  useTitleGenerationEffect({
    sessionId,
    isLoading,
    isTempMode,
    allMessagesLength: allMessages.length,
    setting,
    triggerTempSession,
  });

  useResponsiveSidebarEffect({ setIsParametersSidebarOpen });
};

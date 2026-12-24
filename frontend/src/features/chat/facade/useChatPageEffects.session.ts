import { useEffect, useInsertionEffect, useRef } from "react";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { applySessionOpenedAutomation } from "@/features/chat/automation/runtime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { ChatBoundaryKey, MessageId, SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import type { SessionOpenedOpenReason } from "@/types/workflow/contracts.gen";
import type { ChatHistoryResponse } from "../sessions/chatHistoryQueryTypes";
import { clearLocalActionLedgerForSession } from "../sessions/chatLocalActionLedger";
import { resetSessionScopedUiState, type SessionIdentityState } from "./useChatPageEffects.helpers";
import {
  cancelHistoryLoadFrame,
  type SessionHistorySyncMark,
  syncSessionHistoryState,
} from "./useChatPageEffects.sessionHistory";
import { useSessionHistoryApplyOwner } from "./useChatPageEffects.sessionHistory.applyOwnerRegistration";
import {
  commitSessionHistorySyncMark,
  type SessionHistorySyncMarkChangeHandler,
} from "./useChatPageEffects.sessionHistory.syncMark";
import { queueSessionOpenedAutomation } from "./useChatPageEffects.sessionOpened";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";

interface UseSessionHistoryEffectParams {
  sessionId: SessionId | undefined;
  isTempMode: boolean;
  isLoading: boolean;
  isWorkflowSyncPending: boolean;
  historyData: ChatHistoryResponse | undefined;
  workflows: readonly WorkflowDefinition[];
  clearChat: () => void;
  setCurrentSessionId: (id: SessionId | undefined) => void;
  setTempChatTitle: (title: string | null) => void;
  loadChatHistory: (messages: ChatMessageResponse[], activeId?: MessageId | null) => void;
  pendingActiveMessageIdAfterDelete: React.RefObject<MessageId | null | undefined>;
  preservedActiveMessageId: React.RefObject<MessageId | null | undefined>;
  applySessionOpenedInteractions: (result: Awaited<ReturnType<typeof applySessionOpenedAutomation>>) => void;
  appendActivityLog: (entry: ActivityLogEntry) => void;
  sessionIdentityStateRef: React.RefObject<SessionIdentityState>;
  clearActivityLogsRef: React.RefObject<() => void>;
  clearErrorRef: React.RefObject<() => void>;
  clearWorkflowInteractionsRef: React.RefObject<() => void>;
  loggedErrorRef: React.RefObject<OperationError | null>;
  notifyError: (error: OperationError) => void;
  onNotification: (notification: NotifyUserDescriptor) => void;
  shouldPreserveDirtySaveState: (boundaryKey: ChatBoundaryKey) => boolean;
  crossTabSessionChangeHints?: React.RefObject<Map<SessionId, ChatSessionChangedMutation>>;
  visibleMessages?: Message[];
  activeMessageId?: MessageId | null;
  isFollowingRef?: React.RefObject<boolean>;
  pendingRemotePresentation?: ChatPendingRemotePresentationState;
  dirtySaveBoundaryKeyRef?: React.RefObject<ChatBoundaryKey | null>;
  hasMessageEditDraftRef?: React.RefObject<boolean>;
  lastAppliedSettlementGenerationRef?: React.RefObject<SettlementGeneration | null>;
  justFinishedAwaitingReconciliationRef?: React.RefObject<boolean>;
  lastSyncedSessionKeyRef?: React.RefObject<SessionHistorySyncMark | null>;
  onSessionHistorySyncMarkChange?: SessionHistorySyncMarkChangeHandler;
}
export const useSessionHistoryEffect = ({
  sessionId,
  isTempMode,
  isLoading,
  isWorkflowSyncPending,
  historyData,
  workflows,
  clearChat,
  setCurrentSessionId,
  setTempChatTitle,
  loadChatHistory,
  pendingActiveMessageIdAfterDelete,
  preservedActiveMessageId,
  applySessionOpenedInteractions,
  appendActivityLog,
  sessionIdentityStateRef,
  clearActivityLogsRef,
  clearErrorRef,
  clearWorkflowInteractionsRef,
  loggedErrorRef,
  notifyError,
  onNotification,
  shouldPreserveDirtySaveState,
  crossTabSessionChangeHints,
  visibleMessages,
  activeMessageId = null,
  isFollowingRef,
  pendingRemotePresentation,
  dirtySaveBoundaryKeyRef,
  hasMessageEditDraftRef,
  lastAppliedSettlementGenerationRef: providedLastAppliedSettlementGenerationRef,
  justFinishedAwaitingReconciliationRef: providedJustFinishedAwaitingReconciliationRef,
  lastSyncedSessionKeyRef: providedLastSyncedSessionKeyRef,
  onSessionHistorySyncMarkChange,
}: UseSessionHistoryEffectParams) => {
  const historyLoadFrameRef = useRef<number | null>(null);
  const hasSessionOpenedRef = useRef(false);
  const prevOpenedSessionIdRef = useRef<SessionId | undefined>(undefined);
  const prevIsTempModeRef = useRef(false);
  const prevSessionOpenReasonRef = useRef<SessionOpenedOpenReason | null>(null);
  const enabledSessionOpenedWorkflowSignatureRef = useRef("");
  const sessionOpenedPendingRef = useRef(false);
  const needsRefireRef = useRef(false);
  const localLastSyncedSessionKeyRef = useRef<SessionHistorySyncMark | null>(null);
  const lastSyncedSessionKeyRef = providedLastSyncedSessionKeyRef ?? localLastSyncedSessionKeyRef;
  const localLastAppliedSettlementGenerationRef = useRef<SettlementGeneration | null>(null);
  const lastAppliedSettlementGenerationRef =
    providedLastAppliedSettlementGenerationRef ?? localLastAppliedSettlementGenerationRef;
  const historyStateSessionIdRef = useRef<SessionId | undefined>(sessionId);
  // True from the instant a stream completes (isLoading true -> false) until this tab's own
  // settled runtime history for that completion actually applies. Distinct from isLoading itself:
  // this covers the just-finished window where a remote tab's settled snapshot could otherwise
  // land on top of a not-yet-reconciled local completion.
  const localJustFinishedAwaitingReconciliationRef = useRef(false);
  const justFinishedAwaitingReconciliationRef =
    providedJustFinishedAwaitingReconciliationRef ?? localJustFinishedAwaitingReconciliationRef;
  const prevIsLoadingRef = useRef(isLoading);
  // Recorded at commit, so a discarded render cannot report a completion. An insertion effect runs
  // before every effect that reads the flag.
  useInsertionEffect(() => {
    if (prevIsLoadingRef.current && !isLoading) {
      justFinishedAwaitingReconciliationRef.current = true;
    }
    prevIsLoadingRef.current = isLoading;
  }, [isLoading, justFinishedAwaitingReconciliationRef]);
  // Read via ref (not a dependency) so this effect does not re-run on every message content change
  // (e.g. streaming token updates); the title-only equivalence check only needs the latest snapshot
  // at the moment a new settled runtime history response is being synced.
  const visibleMessagesRef = useLatestRef(visibleMessages);

  useSessionHistoryApplyOwner(sessionId, {
    isLoading,
    loadChatHistory,
    pendingActiveMessageIdAfterDelete,
    preservedActiveMessageId,
    lastSyncedSessionKeyRef,
    onSessionHistorySyncMarkChange,
    crossTabSessionChangeHints,
    visibleMessages,
    activeMessageId,
    lastAppliedSettlementGenerationRef,
    isFollowingRef,
    justFinishedAwaitingReconciliationRef,
    pendingRemotePresentation,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
  });

  useEffect(() => {
    return () => {
      const departedSessionId = historyStateSessionIdRef.current;
      if (departedSessionId !== undefined) {
        clearLocalActionLedgerForSession(departedSessionId);
      }
    };
  }, []);

  useEffect(() => {
    const cancelledRef = { current: false };

    if (historyStateSessionIdRef.current !== sessionId) {
      const departedSessionId = historyStateSessionIdRef.current;
      if (departedSessionId !== undefined) {
        clearLocalActionLedgerForSession(departedSessionId);
      }
      historyStateSessionIdRef.current = sessionId;
      commitSessionHistorySyncMark(lastSyncedSessionKeyRef, null, onSessionHistorySyncMarkChange);
      lastAppliedSettlementGenerationRef.current = null;
      setTempChatTitle(null);
    }

    resetSessionScopedUiState(
      sessionId,
      sessionIdentityStateRef,
      clearActivityLogsRef,
      clearErrorRef,
      clearWorkflowInteractionsRef,
      loggedErrorRef,
    );

    queueSessionOpenedAutomation({
      sessionId,
      isTempMode,
      isWorkflowSyncPending,
      workflows,
      applySessionOpenedInteractions,
      appendActivityLog,
      notifyError,
      onNotification,
      cancelledRef,
      hasSessionOpenedRef,
      prevOpenedSessionIdRef,
      prevIsTempModeRef,
      prevSessionOpenReasonRef,
      enabledSessionOpenedWorkflowSignatureRef,
      sessionOpenedPendingRef,
      needsRefireRef,
    });

    syncSessionHistoryState({
      sessionId,
      isTempMode,
      isLoading,
      historyData,
      clearChat,
      setCurrentSessionId,
      loadChatHistory,
      pendingActiveMessageIdAfterDelete,
      preservedActiveMessageId,
      historyLoadFrameRef,
      lastSyncedSessionKeyRef,
      onSessionHistorySyncMarkChange,
      shouldPreserveDirtySaveState,
      crossTabSessionChangeHints,
      visibleMessages: visibleMessagesRef.current,
      activeMessageId,
      lastAppliedSettlementGenerationRef,
      isFollowingRef,
      justFinishedAwaitingReconciliationRef,
      pendingRemotePresentation,
      dirtySaveBoundaryKeyRef,
      hasMessageEditDraftRef,
    });

    return () => {
      cancelledRef.current = true;
      if (sessionOpenedPendingRef.current) {
        needsRefireRef.current = true;
      }
      cancelHistoryLoadFrame(historyLoadFrameRef);
    };
  }, [
    activeMessageId,
    applySessionOpenedInteractions,
    appendActivityLog,
    clearActivityLogsRef,
    clearChat,
    clearErrorRef,
    clearWorkflowInteractionsRef,
    crossTabSessionChangeHints,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
    historyData,
    isFollowingRef,
    isLoading,
    isTempMode,
    isWorkflowSyncPending,
    loadChatHistory,
    loggedErrorRef,
    notifyError,
    onNotification,
    pendingActiveMessageIdAfterDelete,
    pendingRemotePresentation,
    preservedActiveMessageId,
    sessionIdentityStateRef,
    sessionId,
    setCurrentSessionId,
    setTempChatTitle,
    shouldPreserveDirtySaveState,
    lastAppliedSettlementGenerationRef,
    justFinishedAwaitingReconciliationRef,
    lastSyncedSessionKeyRef,
    onSessionHistorySyncMarkChange,
    workflows,
    visibleMessagesRef,
  ]);
};

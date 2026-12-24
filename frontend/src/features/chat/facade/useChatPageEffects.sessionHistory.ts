import { startTransition } from "react";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import {
  type ChatBoundaryKey,
  type MessageId,
  type SessionId,
  type SettlementGeneration,
  trustedReconciliationEpisodeGeneration,
} from "@/types/semantic-types.gen";
import type { ChatHistoryResponse, SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import type { RuntimeHistoryApplyContext } from "../sessions/runtimeHistoryApplyOwner";
import {
  compareAcceptedRemotePresentationIdentity,
  createRemotePresentationIdentity,
  type RemotePresentationIdentity,
  type RemotePresentationProvenance,
} from "./remotePresentationContract";
import { applySettledHistory } from "./useChatPageEffects.sessionHistory.presentationGate";
import {
  commitSessionHistorySyncMark,
  type SessionHistorySyncMarkChangeHandler,
} from "./useChatPageEffects.sessionHistory.syncMark";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";

/**
 * What this tab last synced into chat state: the temp (unsaved) chat, or a
 * canonical settled runtime identity. The ref starts as `null` ("never
 * synced"). The discriminated union makes the temp case distinguishable by
 * type instead of a sentinel value compared against session identities.
 */
export type SessionHistorySyncMark =
  | { readonly kind: "temp" }
  | {
      readonly kind: "session";
      readonly sessionId: SessionId;
      readonly identity: RemotePresentationIdentity;
      readonly provenance: RemotePresentationProvenance;
    };

const TEMP_SESSION_SYNC_MARK: SessionHistorySyncMark = { kind: "temp" };

const syncMarkIdentity = (mark: SessionHistorySyncMark | null): RemotePresentationIdentity | null =>
  mark?.kind === "session" ? mark.identity : null;

const cancelHistoryLoadFrame = (historyLoadFrameRef: React.RefObject<number | null>) => {
  if (historyLoadFrameRef.current !== null && typeof window !== "undefined") {
    window.cancelAnimationFrame(historyLoadFrameRef.current);
    historyLoadFrameRef.current = null;
  }
};

export interface SyncSessionHistoryStateParams {
  sessionId: SessionId | undefined;
  isTempMode: boolean;
  isLoading: boolean;
  historyData: ChatHistoryResponse | undefined;
  clearChat: () => void;
  setCurrentSessionId: (id: SessionId | undefined) => void;
  loadChatHistory: (messages: ChatMessageResponse[], activeId?: MessageId | null) => void;
  pendingActiveMessageIdAfterDeleteRef: React.RefObject<MessageId | null | undefined>;
  preservedActiveMessageIdRef: React.RefObject<MessageId | null | undefined>;
  historyLoadFrameRef: React.RefObject<number | null>;
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>;
  onSessionHistorySyncMarkChange?: SessionHistorySyncMarkChangeHandler;
  shouldPreserveDirtySaveState?: (boundaryKey: ChatBoundaryKey) => boolean;
  crossTabSessionChangeHints?: React.RefObject<Map<SessionId, ChatSessionChangedMutation>>;
  visibleMessages?: Message[];
  activeMessageId?: MessageId | null;
  lastAppliedSettlementGenerationRef?: React.RefObject<SettlementGeneration | null>;
  isFollowingRef?: React.RefObject<boolean>;
  justFinishedAwaitingReconciliationRef?: React.RefObject<boolean>;
  pendingRemotePresentation?: ChatPendingRemotePresentationState;
  dirtySaveBoundaryKeyRef?: React.RefObject<ChatBoundaryKey | null>;
  hasMessageEditDraftRef?: React.RefObject<boolean>;
}

export const createSessionHistoryIdentity = (
  sessionId: SessionId | undefined,
  historyData: SettledSessionHistoryView | undefined,
): RemotePresentationIdentity | null => {
  if (!sessionId || historyData?.session?.id !== sessionId) {
    return null;
  }

  const runtimeHistory = historyData.runtime_history;
  if (!runtimeHistory || runtimeHistory.session_id !== sessionId) {
    return null;
  }

  return createRemotePresentationIdentity(runtimeHistory);
};

interface ShouldSyncSessionHistoryParams {
  sessionId: SessionId | undefined;
  historyData: SettledSessionHistoryView | undefined;
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>;
  pendingActiveMessageIdAfterDeleteRef: React.RefObject<MessageId | null | undefined>;
}

export const shouldSyncSessionHistory = ({
  sessionId,
  historyData,
  lastSyncedSessionKeyRef,
  pendingActiveMessageIdAfterDeleteRef,
}: ShouldSyncSessionHistoryParams) => {
  if (!sessionId) {
    return lastSyncedSessionKeyRef.current?.kind !== "temp";
  }

  const identity = createSessionHistoryIdentity(sessionId, historyData);
  if (identity === null) {
    return false;
  }

  const currentIdentity = syncMarkIdentity(lastSyncedSessionKeyRef.current);
  if (currentIdentity === null) {
    return true;
  }

  const outcome = compareAcceptedRemotePresentationIdentity(identity, currentIdentity);
  return outcome === "newer" || pendingActiveMessageIdAfterDeleteRef.current !== undefined;
};

/**
 * True when this settled identity has the same clock (revision and settlement generation) as the
 * currently committed sync mark but disagrees on selection: a same-clock-selection-conflict, which
 * can never be a legitimate transport race and must terminal-handoff as a contract failure rather
 * than being silently treated as either a stale non-effect or a newer accepted identity.
 */
export const isSameClockSelectionConflict = (
  sessionId: SessionId | undefined,
  historyData: SettledSessionHistoryView | undefined,
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>,
): boolean => {
  const identity = createSessionHistoryIdentity(sessionId, historyData);
  if (identity === null) {
    return false;
  }
  const currentIdentity = syncMarkIdentity(lastSyncedSessionKeyRef.current);
  if (currentIdentity === null) {
    return false;
  }
  return compareAcceptedRemotePresentationIdentity(identity, currentIdentity) === "contract-conflict";
};

const isMatchingSessionHistory = (
  sessionId: SessionId | undefined,
  historyData: SettledSessionHistoryView | undefined,
) => {
  if (!sessionId) {
    return false;
  }

  return historyData?.session?.id === sessionId;
};

export const syncSessionHistoryState = ({
  sessionId,
  isTempMode,
  isLoading,
  historyData,
  clearChat,
  setCurrentSessionId,
  loadChatHistory,
  pendingActiveMessageIdAfterDeleteRef,
  preservedActiveMessageIdRef,
  historyLoadFrameRef,
  lastSyncedSessionKeyRef,
  onSessionHistorySyncMarkChange,
  shouldPreserveDirtySaveState,
  crossTabSessionChangeHints,
  visibleMessages,
  activeMessageId = null,
  lastAppliedSettlementGenerationRef,
  isFollowingRef,
  justFinishedAwaitingReconciliationRef,
  pendingRemotePresentation,
  dirtySaveBoundaryKeyRef,
  hasMessageEditDraftRef,
}: SyncSessionHistoryStateParams) => {
  cancelHistoryLoadFrame(historyLoadFrameRef);

  const boundaryKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId: sessionId });
  if (shouldPreserveDirtySaveState?.(boundaryKey)) {
    return;
  }

  // In-flight stream: history sync is skipped entirely while streaming once this caller has a
  // visible chat state. A send can begin while the initial session snapshot is still loading;
  // applying it here would replace the optimistic user/assistant messages and stream buffer with
  // stale history. The optional visible state remains optional for low-level callers that use
  // this function only to exercise initial hydration behavior.
  if (sessionId && isLoading && (lastSyncedSessionKeyRef.current !== null || visibleMessages !== undefined)) {
    return;
  }

  const shouldSync = shouldSyncSessionHistory({
    sessionId,
    historyData,
    lastSyncedSessionKeyRef,
    pendingActiveMessageIdAfterDeleteRef,
  });

  if (!sessionId) {
    if (!shouldSync) {
      return;
    }
    commitSessionHistorySyncMark(lastSyncedSessionKeyRef, TEMP_SESSION_SYNC_MARK, onSessionHistorySyncMarkChange);
    clearChat();
    setCurrentSessionId(undefined);
    return;
  }

  if (!historyData?.runtime_history) {
    return;
  }

  if (!isMatchingSessionHistory(sessionId, historyData)) {
    return;
  }

  if (!shouldSync) {
    return;
  }

  const runHistoryLoad = () => {
    historyLoadFrameRef.current = null;
    startTransition(() => {
      const nextSyncIdentity = createSessionHistoryIdentity(sessionId, historyData);
      if (nextSyncIdentity === null) {
        return;
      }
      // This render-driven sync is a second production entry point into the same apply-owner call
      // graph, fed by React Query cache updates rather than a live facade episode; it has no
      // facade-created episode generation to echo, so it synthesizes one for this ack only. Its own
      // identity/sync-mark comparison above (`shouldSyncSessionHistory`) is this path's staleness
      // proof, not the synthesized generation.
      const applyContext: RuntimeHistoryApplyContext = {
        reconciliationTriggerReason: historyData.runtime_reconciliation_reason ?? "route",
        settledIdentity: nextSyncIdentity,
        episodeGeneration: trustedReconciliationEpisodeGeneration(0),
      };
      applySettledHistory(
        nextSyncIdentity,
        {
          sessionId,
          historyData,
          isLoading,
          boundaryKey,
          onSessionHistorySyncMarkChange,
          activeMessageId,
          lastSyncedSessionKeyRef,
          loadChatHistory,
          pendingActiveMessageIdAfterDeleteRef,
          preservedActiveMessageIdRef,
          crossTabSessionChangeHints,
          visibleMessages,
          lastAppliedSettlementGenerationRef,
          isFollowingRef,
          justFinishedAwaitingReconciliationRef,
          pendingRemotePresentation,
          dirtySaveBoundaryKeyRef,
          hasMessageEditDraftRef,
        },
        applyContext,
      );
    });
  };

  if (typeof window === "undefined") {
    runHistoryLoad();
  } else {
    historyLoadFrameRef.current = window.requestAnimationFrame(runHistoryLoad);
  }

  setCurrentSessionId(sessionId);
};

export { cancelHistoryLoadFrame };

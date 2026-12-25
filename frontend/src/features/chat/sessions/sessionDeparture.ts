import type { QueryClient } from "@tanstack/react-query";
import type { NavigateFunction } from "react-router";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import { removeChatHistoryCache } from "./chatHistoryReconciliationTrigger";
import { invalidateSessionRevision } from "./chatSaveCoordinator";
import { cancelReconciliation, clearSessionMutationRecoveryProjection } from "./runtimeReconciliationFacade";

export type SessionDepartureReason = "session-gone";

export interface SessionDepartureEffectPort {
  queryClient: QueryClient;
  getActiveSessionId: () => SessionId | undefined;
  clearChat: () => void;
  setCurrentSessionId: (sessionId: SessionId | undefined) => void;
  navigate: NavigateFunction;
}

export type SessionDepartureCommand = (sessionId: SessionId, reason: SessionDepartureReason) => void;

const clearDeletedSessionState = (queryClient: QueryClient, sessionId: SessionId): void => {
  removeChatHistoryCache(queryClient, sessionId);
  queryClient.removeQueries({ queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId) });
  queryClient.removeQueries({ queryKey: CACHE_KEYS.CHAT_SESSION_META(sessionId) });
  invalidateSessionRevision(sessionId);
  cancelReconciliation(sessionId);
  clearSessionMutationRecoveryProjection(sessionId);
};

export const createSessionDepartureCommand = ({
  queryClient,
  getActiveSessionId,
  clearChat,
  setCurrentSessionId,
  navigate,
}: SessionDepartureEffectPort): SessionDepartureCommand => {
  const handledReasonsBySession = new Map<SessionId, Set<SessionDepartureReason>>();

  return (sessionId, reason) => {
    const handledReasons = handledReasonsBySession.get(sessionId) ?? new Set<SessionDepartureReason>();
    if (handledReasons.has(reason)) return;
    handledReasons.add(reason);
    handledReasonsBySession.set(sessionId, handledReasons);

    clearDeletedSessionState(queryClient, sessionId);
    if (getActiveSessionId() !== sessionId) return;

    clearChat();
    setCurrentSessionId(undefined);
    void navigate(ROUTES.CHAT);
  };
};

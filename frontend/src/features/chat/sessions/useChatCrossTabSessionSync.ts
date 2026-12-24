import type { QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useInsertionEffect, useRef } from "react";
import type { NavigateFunction } from "react-router";
import { CACHE_KEYS } from "@/constants/cache";
import { crossTabEventService } from "@/services/crossTabEventBus";
import {
  CHAT_SESSION_CHANGED_MUTATION,
  type ChatSessionChangedMutation,
  CROSS_TAB_EVENT_TYPE,
} from "@/services/crossTabEvents";
import type { SessionId } from "@/types/semantic-types.gen";
import {
  closeSessionMutationGate,
  registerSessionMutationGateClosedListener,
  waitForPersistedMutationIdle,
} from "./chatSaveCoordinator";
import { startSessionMutationRecoveryProjection } from "./runtimeReconciliationFacade";
import { requestImmediateReconciliationRetry } from "./runtimeReconciliationFacade.episode";
import type { SessionDepartureCommand } from "./sessionDeparture";
import { useOptionalSessionDepartureManager } from "./sessionDepartureManager";

interface UseChatCrossTabSessionSyncParams {
  queryClient: QueryClient;
  currentSessionId: SessionId | undefined;
  isStreaming: boolean;
  navigate: NavigateFunction;
  setCurrentSessionId: (id: SessionId | undefined) => void;
  clearChat: () => void;
  departureCommand?: SessionDepartureCommand;
  crossTabSessionChangeHintsRef?: React.RefObject<Map<SessionId, ChatSessionChangedMutation>>;
}

// title-updated does not change the message tree, so a same-tab consumer only needs the
// display-facing session list/meta invalidation for the title text itself. Every mutation kind,
// including title-updated, still unknowns the aggregate revision and closes the persisted mutation
// gate (revision freshness contract), so every kind also needs the canonical runtime-history recovery below to
// reopen the gate through a settled runtime history accepted apply. Exported so the accepted-apply
// chokepoint (syncSessionHistoryState) can tell a title-only hint apart from a graph-changing one
// without re-deriving the same closed-vocabulary check.
export const isGraphMutation = (mutation: ChatSessionChangedMutation): boolean =>
  mutation !== CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED;

const invalidateSessionList = (queryClient: QueryClient): void => {
  void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
};

// Display-facing invalidation: the session list row and the single-session meta query used by
// title consumers (page title, header editor, export/copy labels). Never invalidates
// CHAT_HISTORY/WORKFLOW_EXECUTION_HISTORY_BASE, so it cannot trigger canonical recovery.
const invalidateSessionDisplay = (queryClient: QueryClient, sessionId: SessionId): void => {
  invalidateSessionList(queryClient);
  void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSION_META(sessionId) });
};

// Canonical recovery invalidation: triggers the runtime-history reconciliation that recovers the
// visible message tree and aggregate revision. Must stay in lockstep with mutation kinds other
// than title-updated; production subscriber behavior for those kinds is unchanged by this task.
// The event subscriber and the gate-closed listener can both reach this path for one mutation.
// Keeping an active fetch alive lets the reconciliation facade deliver its settled result instead
// of having a duplicate invalidation abort the query's request-local lease. The explicit facade
// wake also handles the case where React Query declines to invoke a second query function while
// the first recovery request is still fetching.
const invalidateSessionHistory = async (queryClient: QueryClient, sessionId: SessionId): Promise<void> => {
  requestImmediateReconciliationRetry(sessionId);
  await Promise.all([
    queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) }, { cancelRefetch: false }),
    queryClient.invalidateQueries(
      { queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId) },
      { cancelRefetch: false },
    ),
  ]);
};

export const useChatCrossTabSessionSync = ({
  queryClient,
  currentSessionId,
  isStreaming,
  departureCommand: providedDepartureCommand,
  crossTabSessionChangeHintsRef: providedCrossTabSessionChangeHintsRef,
}: UseChatCrossTabSessionSyncParams): React.RefObject<Map<SessionId, ChatSessionChangedMutation>> => {
  const currentSessionIdRef = useRef(currentSessionId);
  const isStreamingRef = useRef(isStreaming);
  const pendingChangedSessionIdsRef = useRef(new Set<SessionId>());
  const pendingGateRecoveryWaitersRef = useRef(new Map<SessionId, Set<() => void>>());
  const pendingDeletedSessionIdRef = useRef<SessionId | null>(null);
  const manager = useOptionalSessionDepartureManager();
  const departureCommand = providedDepartureCommand ?? manager?.command;
  // Sessions whose visible history should converge to the latest leaf on next apply, because the
  // refetch was triggered by another tab's canonical change rather than same-tab navigation. The
  // recorded mutation kind lets the accepted-apply chokepoint tell a title-only hint (eligible for
  // the non-effect equivalence shortcut) apart from a graph-changing hint (always applies).
  const localCrossTabSessionChangeHintsRef = useRef(new Map<SessionId, ChatSessionChangedMutation>());
  const crossTabSessionChangeHintsRef = providedCrossTabSessionChangeHintsRef ?? localCrossTabSessionChangeHintsRef;
  const recordCrossTabSessionChangeHint = useCallback(
    (sessionId: SessionId, mutation: ChatSessionChangedMutation) => {
      crossTabSessionChangeHintsRef.current.set(sessionId, mutation);
    },
    [crossTabSessionChangeHintsRef],
  );

  // An insertion effect, so the hints are cleared before any effect of the new session reads them.
  useInsertionEffect(() => {
    if (currentSessionIdRef.current !== currentSessionId) {
      // A hint recorded for the session being left behind is never consumed by that session's own
      // history sync again (its own useSessionHistoryEffect instance tears down on navigation) and
      // would otherwise leak: reopening the same session later would spuriously prefer the latest
      // leaf on the very next load, which is a plain same-tab session open, not a cross-tab hint.
      crossTabSessionChangeHintsRef.current.clear();
    }
    currentSessionIdRef.current = currentSessionId;
    isStreamingRef.current = isStreaming;
  }, [currentSessionId, isStreaming, crossTabSessionChangeHintsRef]);

  useEffect(() => {
    if (isStreaming) {
      return;
    }

    const pendingDeletedSessionId = pendingDeletedSessionIdRef.current;
    pendingDeletedSessionIdRef.current = null;
    if (pendingDeletedSessionId !== null) {
      departureCommand?.(pendingDeletedSessionId, "session-gone");
    }

    const pendingChangedSessionIds = pendingChangedSessionIdsRef.current;
    pendingChangedSessionIdsRef.current = new Set();
    for (const sessionId of pendingChangedSessionIds) {
      void invalidateSessionHistory(queryClient, sessionId).finally(() => {
        const waiters = pendingGateRecoveryWaitersRef.current.get(sessionId);
        pendingGateRecoveryWaitersRef.current.delete(sessionId);
        waiters?.forEach((resolve) => {
          resolve();
        });
      });
    }
  }, [departureCommand, isStreaming, queryClient]);

  useEffect(() => {
    // A gate close (cross-tab hint or a 409) needs a targeted canonical recovery to ever reopen it.
    // chatSaveCoordinator.ts has no QueryClient, so it notifies here instead; this starts the same
    // single-flight recovery a cross-tab hint would (deferred while this tab owns an in-flight
    // stream buffer, same as the subscriber below). A 409's own failed task is still the persisted
    // mutation queue's tail at the moment the gate closes, so recovery also waits for that queue to
    // go idle first; otherwise the settled runtime-history response would still observe an in-flight
    // persisted mutation and never reach accepted apply.
    const unregister = registerSessionMutationGateClosedListener((sessionId, context) => {
      startSessionMutationRecoveryProjection(sessionId, context?.reconciliationTriggerReason ?? "event");
      // Visible recovery owns the local-stream trigger and schedules it after its lifecycle/React
      // idle boundary. Starting another query here would race that owner and can cancel its apply.
      if (context?.reconciliationTriggerReason === "local-stream") return;
      return waitForPersistedMutationIdle(sessionId).then(() => {
        if (isStreamingRef.current) {
          pendingChangedSessionIdsRef.current.add(sessionId);
          return new Promise<void>((resolve) => {
            const waiters = pendingGateRecoveryWaitersRef.current.get(sessionId) ?? new Set();
            waiters.add(resolve);
            pendingGateRecoveryWaitersRef.current.set(sessionId, waiters);
          });
        }
        return invalidateSessionHistory(queryClient, sessionId);
      });
    });
    return () => {
      unregister();
      for (const waiters of pendingGateRecoveryWaitersRef.current.values()) {
        waiters.forEach((resolve) => {
          resolve();
        });
      }
      pendingGateRecoveryWaitersRef.current.clear();
    };
  }, [queryClient]);

  useEffect(() => {
    const unsubscribeChanged = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.CHAT_SESSION_CHANGED, (event) => {
      const { sessionId, mutation } = event.payload;
      // Every mutation kind, including title-updated, unknowns the session revision and closes the
      // persisted mutation gate in this same event turn (revision freshness contract); only a settled runtime
      // history accepted apply reopens it. This never adopts the event payload as the revision.
      closeSessionMutationGate(sessionId);
      invalidateSessionDisplay(queryClient, sessionId);
      if (currentSessionIdRef.current !== sessionId) {
        return;
      }
      recordCrossTabSessionChangeHint(sessionId, mutation);
      if (isStreamingRef.current) {
        pendingChangedSessionIdsRef.current.add(sessionId);
        return;
      }
      void invalidateSessionHistory(queryClient, sessionId);
    });

    const unsubscribeDeleted = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED, (event) => {
      const { sessionId } = event.payload;
      invalidateSessionList(queryClient);
      if (currentSessionIdRef.current !== sessionId) {
        departureCommand?.(sessionId, "session-gone");
        return;
      }
      if (isStreamingRef.current) {
        pendingDeletedSessionIdRef.current = sessionId;
        return;
      }
      departureCommand?.(sessionId, "session-gone");
    });

    return () => {
      unsubscribeChanged();
      unsubscribeDeleted();
    };
  }, [departureCommand, queryClient, recordCrossTabSessionChangeHint]);

  return crossTabSessionChangeHintsRef;
};

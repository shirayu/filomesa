import { useEffect, useState } from "react";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { SessionId } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "../sessions/chatHistoryQueryTypes";
import { classifySessionIdentityTransition, type SessionIdentityState } from "./useChatPageEffects.helpers";
import { createSessionHistoryIdentity, type SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";

/**
 * True while `sessionId` is the id currently being promoted (see `SessionIdentityState` in
 * `useChatPageEffects.helpers.ts`). Once a settled sync mark for that same id is observed, the caller
 * clears `promotingSessionId` and this becomes false again, even if the id itself does not change again.
 */
export const isPromotingSessionId = (state: SessionIdentityState, sessionId: SessionId | undefined): boolean =>
  sessionId !== undefined && state.promotingSessionId === sessionId;

/**
 * Standard "avoid a loading flash" reveal delay: a fetch that resolves within this window never
 * shows the "Loading..." label at all. Text is only justified once a wait has actually persisted
 * long enough for a user to perceive it (see Nielsen Norman Group response-time guidance).
 */
const SWITCH_INDICATOR_REVEAL_DELAY_MS = 200;

/** Closed vocabulary for the page-level chat presentation gate. */
export const CHAT_SESSION_PRESENTATION_STATUS = {
  ready: "ready",
  loading: "loading",
  error: "error",
} as const;

export type ChatSessionPresentationStatus =
  (typeof CHAT_SESSION_PRESENTATION_STATUS)[keyof typeof CHAT_SESSION_PRESENTATION_STATUS];

interface DerivePresentationStatusParams {
  isTempMode: boolean;
  sessionId: SessionId | undefined;
  historyData: ChatHistoryResponse | undefined;
  historyError: unknown;
  syncMarkSnapshot: SessionHistorySyncMark | null;
  /**
   * True while `sessionId` is still within its promote episode (see `useSessionIdentityTransition`):
   * the visible tree belongs to a session that just got its first-ever id (undefined -> id) and has
   * not yet been reclassified as a switch away from it. Only suppresses the `loading` fallback below;
   * an actual `historyError` still surfaces so a real failure is never hidden behind promote.
   */
  isPromotePending: boolean;
}

/**
 * Persisted-session ready condition: some settled history revision for the requested session must
 * already be applied to the visible tree (the sync mark belongs to this session). This intentionally
 * does not require the applied revision to equal the latest fetched revision: a remote update the
 * presentation safety gate is holding back as a pending snapshot (see
 * `useChatPendingRemotePresentation`) advances `historyData` without applying it, and that is a
 * stable "pending" state for this page gate, not a session switch in progress. A session switch is
 * distinguished by the sync mark being absent or still pointing at a different (previous) session.
 *
 * `isPromotePending` is the same style of exemption for a different cause: a new session's first
 * autosave assigns its id (undefined -> id), which is not a switch away from another session and must
 * not show the switch overlay while the session-history sync pipeline (rAF apply, sync mark snapshot)
 * catches up to that new id.
 */
export const deriveChatSessionPresentationStatus = ({
  isTempMode,
  sessionId,
  historyData,
  historyError,
  syncMarkSnapshot,
  isPromotePending,
}: DerivePresentationStatusParams): ChatSessionPresentationStatus => {
  // Temp mode and "no requested session" both disable the history query (see
  // `useChatHistory(isTempMode ? null : sessionId || null, ...)` in useChatPageState.ts), so neither
  // has anything to wait for.
  if (isTempMode || !sessionId) {
    return CHAT_SESSION_PRESENTATION_STATUS.ready;
  }

  // A settled identity requires the generated runtime payload to already be present, so an
  // in-flight fetch that has not yet settled cannot be mistaken for readiness via a stale mark.
  const hasSettledHistoryForRequestedSession =
    createSessionHistoryIdentity(sessionId, historyData) !== null && historyData?.session.id === sessionId;
  const appliedForRequestedSession = syncMarkSnapshot?.kind === "session" && syncMarkSnapshot.sessionId === sessionId;

  if (hasSettledHistoryForRequestedSession && appliedForRequestedSession) {
    return CHAT_SESSION_PRESENTATION_STATUS.ready;
  }

  if (historyError) {
    return CHAT_SESSION_PRESENTATION_STATUS.error;
  }

  if (isPromotePending) {
    return CHAT_SESSION_PRESENTATION_STATUS.ready;
  }

  return CHAT_SESSION_PRESENTATION_STATUS.loading;
};

interface UseChatSessionPresentationStatusParams {
  sessionId: SessionId | undefined;
  isTempMode: boolean;
  historyData: ChatHistoryResponse | undefined;
  historyError: unknown;
  syncMarkSnapshot: SessionHistorySyncMark | null;
  sessionIdentityStateRef: React.RefObject<SessionIdentityState>;
}

/**
 * Combines the reactive sync-mark projection, promote-episode clearing, and status derivation into
 * the single unit `useChatSessionLifecycle` needs each render. The history apply owner retains the
 * mutable ref for synchronous safety decisions, while this hook consumes the state projection.
 */
export const useChatSessionPresentationStatus = ({
  sessionId,
  isTempMode,
  historyData,
  historyError,
  syncMarkSnapshot,
  sessionIdentityStateRef,
}: UseChatSessionPresentationStatusParams): ChatSessionPresentationStatus => {
  const sessionIdentityState = sessionIdentityStateRef.current;
  // A new session mark for the id currently being promoted proves the sync pipeline caught up to
  // it; clear the promote episode so a later, genuine switch away from this id is not exempted too.
  if (
    sessionIdentityState.promotingSessionId !== undefined &&
    syncMarkSnapshot?.kind === "session" &&
    syncMarkSnapshot.sessionId === sessionIdentityState.promotingSessionId
  ) {
    sessionIdentityState.promotingSessionId = undefined;
  }
  // The session-history effect records the transition after commit. Derive the transition from the
  // previous committed id as well, so the first render after undefined -> id is ready even before
  // that passive effect can populate promotingSessionId. This is render-time derivation only: the
  // effect remains responsible for session-scoped cleanup and recording the episode.
  const isPromotePending =
    classifySessionIdentityTransition(sessionIdentityState.previousSessionId, sessionId) === "promote" ||
    isPromotingSessionId(sessionIdentityState, sessionId);
  return deriveChatSessionPresentationStatus({
    isTempMode,
    sessionId,
    historyData,
    historyError,
    isPromotePending,
    syncMarkSnapshot,
  });
};

/**
 * Whether the "Loading..." text inside the switch overlay should be revealed. This is a separate
 * concern from whether the overlay itself is shown:
 *
 * - The overlay (see `presentationStatus`/`ChatMessageListSection`'s `switchIndicator`) is a safety
 *   gate: it must stay opaque for as long as the visible tree has not caught up with the requested
 *   session, including the single-frame gap the sync scheduler's `requestAnimationFrame` batching
 *   introduces even on a cache hit (see "Reduce chat history switch render cost"). That gap is not a
 *   real wait and must not be widened just to avoid a text flash.
 * - The "Loading..." text is only warranted while the browser is actually waiting on the network
 *   (`historyIsFetching`, react-query's `isFetching`), which is `false` throughout a cache hit. A
 *   cache-hit switch therefore never reveals the text at all, regardless of the overlay's presence.
 *   A real fetch still only reveals text once it has been in flight past
 *   `SWITCH_INDICATOR_REVEAL_DELAY_MS`, so a fast round trip does not flash it either.
 */
export const useSwitchIndicatorVisible = (historyIsFetching: boolean): boolean => {
  const [visible, setVisible] = useState(false);

  useAdjustStateOnChange(historyIsFetching, () => {
    if (!historyIsFetching) setVisible(false);
  });
  useEffect(() => {
    if (!historyIsFetching) return;

    const timer = window.setTimeout(() => setVisible(true), SWITCH_INDICATOR_REVEAL_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [historyIsFetching]);

  return visible;
};

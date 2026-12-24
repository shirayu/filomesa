import { useCallback, useEffect, useRef, useState } from "react";
import { GENERATION_HINT_EXPIRY_MS } from "@/features/chat/sessions/chatSessionGenerationEvents";
import { useLatestRef } from "@/hooks/useLatestRef";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CHAT_SESSION_GENERATION_PHASE, CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import type { GenerationEpisodeId, SessionId } from "@/types/semantic-types.gen";

export interface UseChatCrossTabGenerationHintParams {
  currentSessionId: SessionId | undefined;
}

export interface ChatCrossTabGenerationHintState {
  /**
   * True while another tab is believed to be generating in the currently visible session. This is
   * a lossy, tab-local display hint: it is never persisted, never published as a cross-tab event
   * source, and never used as proof of canonical state or as a mutation gate.
   */
  isRemoteGenerationActive: boolean;
}

interface TrackedGenerationEpisode {
  episodeId: GenerationEpisodeId;
  expiryHandle: number;
}

type TrackedGenerationEpisodes = Map<GenerationEpisodeId, TrackedGenerationEpisode>;

// Passes the handle to the callback so that it can recognize a superseded timer.
const startExpiryTimer = (onExpire: (handle: number) => void): number => {
  // lint: timer-lifecycle-exempt - one expiry timer per tracked episode, cleared through the episode map (a single-slot scheduler cannot own them)
  const handle: number = window.setTimeout(() => onExpire(handle), GENERATION_HINT_EXPIRY_MS);
  return handle;
};

/**
 * Tracks cross-tab generation episodes as display-only hints. The canonical session snapshot
 * cannot prove an in-flight generation in another tab until its persisted terminal, and the
 * started/heartbeat/ended hints themselves can be lost, so every clear path is self-clearing:
 * matching terminal, session deletion, heartbeat expiry, focus/visibility canonical re-check,
 * leaving the session, and unmount. A heartbeat re-establishes the hint for its named episode,
 * which recovers from a lost started event or a focus re-check within one heartbeat interval.
 * `chat.session.changed` is intentionally not consumed here; its canonical recovery is owned by
 * the session sync subscriber and must not directly clear another episode's hint.
 */
export const useChatCrossTabGenerationHint = ({
  currentSessionId,
}: UseChatCrossTabGenerationHintParams): ChatCrossTabGenerationHintState => {
  const episodesRef = useRef(new Map<SessionId, TrackedGenerationEpisodes>());
  const currentSessionIdRef = useLatestRef(currentSessionId);
  const previousSessionIdRef = useRef<SessionId | undefined>(currentSessionId);
  const [isRemoteGenerationActive, setIsRemoteGenerationActive] = useState(false);

  const refreshHintState = useCallback(() => {
    const visibleSessionId = currentSessionIdRef.current;
    setIsRemoteGenerationActive(
      visibleSessionId !== undefined && (episodesRef.current.get(visibleSessionId)?.size ?? 0) > 0,
    );
  }, [currentSessionIdRef]);

  const dropEpisode = useCallback(
    (sessionId: SessionId, episodeId: GenerationEpisodeId): void => {
      const sessionEpisodes = episodesRef.current.get(sessionId);
      if (sessionEpisodes === undefined) {
        return;
      }
      const tracked = sessionEpisodes.get(episodeId);
      if (tracked === undefined) {
        return;
      }
      window.clearTimeout(tracked.expiryHandle);
      sessionEpisodes.delete(episodeId);
      if (sessionEpisodes.size === 0) {
        episodesRef.current.delete(sessionId);
      }
      refreshHintState();
    },
    [refreshHintState],
  );

  const dropAllEpisodes = useCallback(
    (sessionId: SessionId): void => {
      const sessionEpisodes = episodesRef.current.get(sessionId);
      if (sessionEpisodes === undefined) {
        return;
      }
      for (const tracked of sessionEpisodes.values()) {
        window.clearTimeout(tracked.expiryHandle);
      }
      episodesRef.current.delete(sessionId);
      refreshHintState();
    },
    [refreshHintState],
  );

  const upsertEpisode = useCallback(
    (sessionId: SessionId, episodeId: GenerationEpisodeId): void => {
      const sessionEpisodes =
        episodesRef.current.get(sessionId) ?? new Map<GenerationEpisodeId, TrackedGenerationEpisode>();
      const existing = sessionEpisodes.get(episodeId);
      if (existing !== undefined) {
        window.clearTimeout(existing.expiryHandle);
      }
      // The deadline is owned by GENERATION_HINT_EXPIRY_MS and stays longer than the producer
      // heartbeat interval plus tolerated delivery delay, so one delayed heartbeat keeps the hint.
      const expiryHandle = startExpiryTimer((firedHandle) => {
        const tracked = episodesRef.current.get(sessionId)?.get(episodeId);
        if (tracked !== undefined && tracked.expiryHandle === firedHandle) {
          const currentSessionEpisodes = episodesRef.current.get(sessionId);
          currentSessionEpisodes?.delete(episodeId);
          if (currentSessionEpisodes?.size === 0) {
            episodesRef.current.delete(sessionId);
          }
          refreshHintState();
        }
      });
      sessionEpisodes.set(episodeId, { episodeId, expiryHandle });
      episodesRef.current.set(sessionId, sessionEpisodes);
      refreshHintState();
    },
    [refreshHintState],
  );

  // Leaving a session drops its hint entry: the hint is only consumed for the visible session,
  // and a still-active episode is re-announced by its next heartbeat when the user returns.
  useEffect(() => {
    const previousSessionId = previousSessionIdRef.current;
    previousSessionIdRef.current = currentSessionId;
    if (previousSessionId !== undefined && previousSessionId !== currentSessionId) {
      dropAllEpisodes(previousSessionId);
    }
    refreshHintState();
  }, [currentSessionId, dropAllEpisodes, refreshHintState]);

  useEffect(() => {
    const unsubscribeGenerationState = crossTabEventService.subscribe(
      CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE,
      (event) => {
        const { sessionId, episodeId, phase } = event.payload;
        if (phase === CHAT_SESSION_GENERATION_PHASE.STARTED || phase === CHAT_SESSION_GENERATION_PHASE.HEARTBEAT) {
          // Started and heartbeat both announce a live episode. Heartbeat also re-establishes the
          // hint after a lost started event or a focus/visibility canonical re-check, so a
          // still-generating episode reappears within one heartbeat interval.
          upsertEpisode(sessionId, episodeId);
          return;
        }
        if (!episodesRef.current.get(sessionId)?.has(episodeId)) {
          // Stale or foreign terminal: losing or reordering hints is tolerated for a display hint.
          return;
        }
        dropEpisode(sessionId, episodeId);
      },
    );

    const unsubscribeDeleted = crossTabEventService.subscribe(CROSS_TAB_EVENT_TYPE.CHAT_SESSION_DELETED, (event) => {
      dropAllEpisodes(event.payload.sessionId);
    });

    return () => {
      unsubscribeGenerationState();
      unsubscribeDeleted();
    };
  }, [dropAllEpisodes, dropEpisode, upsertEpisode]);

  // Canonical re-check on focus/visibility return: the canonical snapshot cannot prove an
  // in-flight cross-tab generation, so the hint is dropped and the next heartbeat repopulates it.
  // This may produce false negatives after background suspension; the hint is a lossy UX state
  // and never a correctness or mutation authority.
  useEffect(() => {
    const reconcileHintsAgainstCanonicalState = () => {
      if (episodesRef.current.size === 0) {
        return;
      }
      for (const sessionEpisodes of episodesRef.current.values()) {
        for (const tracked of sessionEpisodes.values()) {
          window.clearTimeout(tracked.expiryHandle);
        }
      }
      episodesRef.current.clear();
      refreshHintState();
    };
    const handleVisibilityChange = () => {
      if (document.visibilityState === "visible") {
        reconcileHintsAgainstCanonicalState();
      }
    };
    const handleFocus = () => {
      reconcileHintsAgainstCanonicalState();
    };
    document.addEventListener("visibilitychange", handleVisibilityChange);
    window.addEventListener("focus", handleFocus);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
      window.removeEventListener("focus", handleFocus);
    };
  }, [refreshHintState]);

  // Unmount clears every tracked episode and timer so no hint state outlives its owner.
  useEffect(() => {
    return () => {
      for (const sessionEpisodes of episodesRef.current.values()) {
        for (const tracked of sessionEpisodes.values()) {
          window.clearTimeout(tracked.expiryHandle);
        }
      }
      episodesRef.current.clear();
    };
  }, []);

  return { isRemoteGenerationActive };
};

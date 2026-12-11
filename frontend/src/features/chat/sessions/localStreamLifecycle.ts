import type { SessionId } from "@/types/semantic-types.gen";

export interface LocalStreamLifecycleSnapshot {
  readonly sequence: number;
  readonly activeEpisodeCount: number;
}

export interface LocalStreamEpisode {
  end(): void;
}

export type LocalStreamLifecycleListener = (snapshot: LocalStreamLifecycleSnapshot) => void;

export interface LocalStreamLifecycle {
  begin(sessionId: SessionId): LocalStreamEpisode;
  snapshot(sessionId: SessionId): LocalStreamLifecycleSnapshot;
  subscribe(sessionId: SessionId, listener: LocalStreamLifecycleListener): () => void;
}

interface SessionLifecycleState {
  sequence: number;
  activeEpisodes: Set<LocalStreamEpisode>;
  listeners: Set<LocalStreamLifecycleListener>;
}

const createSessionLifecycleState = (): SessionLifecycleState => ({
  sequence: 0,
  activeEpisodes: new Set(),
  listeners: new Set(),
});

const createSnapshot = (state: SessionLifecycleState): LocalStreamLifecycleSnapshot => ({
  sequence: state.sequence,
  activeEpisodeCount: state.activeEpisodes.size,
});

const notifyListeners = (state: SessionLifecycleState): void => {
  const snapshot = createSnapshot(state);
  for (const listener of state.listeners) {
    listener(snapshot);
  }
};

/** Returns whether a probe observed or overlapped a local stream episode. */
export const hasLocalStreamActivitySince = (
  probeSnapshot: LocalStreamLifecycleSnapshot,
  currentSnapshot: LocalStreamLifecycleSnapshot,
): boolean => probeSnapshot.activeEpisodeCount > 0 || probeSnapshot.sequence !== currentSnapshot.sequence;

/**
 * Creates page-owned lifecycle state for persisted local streams. The factory is intentionally
 * called by the page composition owner so no stream state is shared across page instances.
 */
export const createLocalStreamLifecycle = (): LocalStreamLifecycle => {
  const sessions = new Map<SessionId, SessionLifecycleState>();

  const getSessionState = (sessionId: SessionId): SessionLifecycleState => {
    const existing = sessions.get(sessionId);
    if (existing) return existing;
    const created = createSessionLifecycleState();
    sessions.set(sessionId, created);
    return created;
  };

  return {
    begin(sessionId) {
      const state = getSessionState(sessionId);
      let ended = false;
      const episode: LocalStreamEpisode = {
        end() {
          if (ended) return;
          ended = true;
          if (!state.activeEpisodes.delete(episode)) return;
          state.sequence += 1;
          notifyListeners(state);
        },
      };
      state.activeEpisodes.add(episode);
      state.sequence += 1;
      notifyListeners(state);
      return episode;
    },
    snapshot(sessionId) {
      return createSnapshot(getSessionState(sessionId));
    },
    subscribe(sessionId, listener) {
      const state = getSessionState(sessionId);
      state.listeners.add(listener);
      return () => {
        state.listeners.delete(listener);
      };
    },
  };
};

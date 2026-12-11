import { v4 as uuidv4 } from "uuid";
import { crossTabEventService } from "@/services/crossTabEventBus";
import {
  CHAT_SESSION_GENERATION_PHASE,
  type ChatSessionGenerationPhase,
  CROSS_TAB_EVENT_TYPE,
} from "@/services/crossTabEvents";
import type { GenerationEpisodeId, SessionId } from "@/types/semantic-types.gen";
import { parseGenerationEpisodeId } from "@/types/semantic-types.gen";

// Heartbeat cadence for the lossy cross-tab generation hint. One named production constant owns
// the cadence so producer and subscriber timing cannot drift apart silently.
export const GENERATION_HINT_HEARTBEAT_INTERVAL_MS = 5_000;

// Subscriber-side deadline for a generation episode hint. It must stay longer than the heartbeat
// interval plus the tolerated delivery delay, so one delayed or dropped heartbeat does not drop a
// live episode hint. Owned by a named production constant, never derived at the call site.
export const GENERATION_HINT_EXPIRY_MS = 20_000;

const publishChatSessionGenerationState = (
  sessionId: SessionId,
  episodeId: GenerationEpisodeId,
  phase: ChatSessionGenerationPhase,
): void => {
  crossTabEventService.publish({
    type: CROSS_TAB_EVENT_TYPE.CHAT_SESSION_GENERATION_STATE,
    payload: { sessionId, episodeId, phase },
  });
};

export interface GenerationEpisodeBroadcast {
  readonly episodeId: GenerationEpisodeId;
  /** Publishes the terminal phase and stops the heartbeat. Idempotent. */
  stop(): void;
}

export interface GenerationEpisodeBroadcastOptions {
  randomId?: () => string;
  setIntervalFn?: (handler: () => void, intervalMs: number) => number;
  clearIntervalFn?: (handle: number) => void;
}

/**
 * Broadcasts one generation episode as lossy cross-tab hints: `started` immediately, a `heartbeat`
 * on every interval while the episode is active, and `ended` exactly once from `stop()`. The
 * episode identity is generated here and reused for every phase so receivers can causally match
 * the terminal against the start; it is never the transport event ID or a session revision.
 */
export const startGenerationEpisodeBroadcast = (
  sessionId: SessionId,
  options: GenerationEpisodeBroadcastOptions = {},
): GenerationEpisodeBroadcast => {
  const randomId = options.randomId ?? uuidv4;
  const setIntervalFn = options.setIntervalFn ?? ((handler, intervalMs) => window.setInterval(handler, intervalMs));
  const clearIntervalFn = options.clearIntervalFn ?? ((handle) => window.clearInterval(handle));
  const episodeId = parseGenerationEpisodeId(randomId());
  publishChatSessionGenerationState(sessionId, episodeId, CHAT_SESSION_GENERATION_PHASE.STARTED);
  let stopped = false;
  const heartbeatHandle = setIntervalFn(() => {
    publishChatSessionGenerationState(sessionId, episodeId, CHAT_SESSION_GENERATION_PHASE.HEARTBEAT);
  }, GENERATION_HINT_HEARTBEAT_INTERVAL_MS);
  return {
    episodeId,
    stop(): void {
      if (stopped) {
        return;
      }
      stopped = true;
      clearIntervalFn(heartbeatHandle);
      publishChatSessionGenerationState(sessionId, episodeId, CHAT_SESSION_GENERATION_PHASE.ENDED);
    },
  };
};

// Sessions that are not persisted yet have no cross-tab routing identity, so they do not
// broadcast generation hints.
export const startEpisodeBroadcastForStream = (sessionId: SessionId | undefined): GenerationEpisodeBroadcast | null => {
  if (sessionId === undefined) {
    return null;
  }
  return startGenerationEpisodeBroadcast(sessionId);
};

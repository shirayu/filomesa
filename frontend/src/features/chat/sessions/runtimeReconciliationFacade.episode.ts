import type { SessionId } from "@/types/semantic-types.gen";
import type { ReconciliationOutcome } from "./runtimeReconciliationAttempt";
import type { ReconciliationTriggerReason, RuntimeReconciliationFacadeOptions } from "./runtimeReconciliationFacade";

/**
 * A caller-local lease held by one `runReconciliationTriggerRequest` request, for as long as that
 * request is the primary starter, the timer-wake caller, or the current latest deferred trigger of
 * an episode. Releasing the last remaining lease stops the episode's transport/timer/apply-owner
 * reach without touching `stopped`, which lifecycle hard cancel (`cancelReconciliation`) still owns
 * exclusively.
 */
export type CallerLease = symbol;

export interface EpisodeState {
  generation: number;
  stopped: boolean;
  deferredTrigger: ReconciliationTriggerReason | null;
  deferredOptions: RuntimeReconciliationFacadeOptions | null;
  /** The lease of the request currently registered as the latest deferred trigger, if any. */
  deferredLease: CallerLease | null;
  timerHandle: ReturnType<typeof setTimeout> | null;
  timerGeneration: number | null;
  wakeTimer: (() => void) | null;
  retryRequested: boolean;
  inFlight: Promise<void> | null;
  transportAbortController: AbortController | null;
  deferredOutcomeJoiners: Array<(outcome: ReconciliationOutcome) => void>;
  lastAppliedGeneration: number | null;
  activeCallerLeases: Set<CallerLease>;
}

export const episodes = new Map<SessionId, EpisodeState>();

export const getOrCreateEpisode = (sessionId: SessionId): EpisodeState => {
  const existing = episodes.get(sessionId);
  if (existing) return existing;
  const created: EpisodeState = {
    generation: 0,
    stopped: false,
    deferredTrigger: null,
    deferredOptions: null,
    deferredLease: null,
    timerHandle: null,
    timerGeneration: null,
    wakeTimer: null,
    retryRequested: false,
    inFlight: null,
    transportAbortController: null,
    deferredOutcomeJoiners: [],
    lastAppliedGeneration: null,
    activeCallerLeases: new Set(),
  };
  episodes.set(sessionId, created);
  return created;
};

/**
 * Discards a pending retry timer. The wait promise is not completed here: callers that wake the
 * episode do so themselves, and `discardTimerAndFinishWait` is for callers that invalidate it.
 */
export const clearTimer = (episode: EpisodeState): void => {
  if (episode.timerHandle !== null) {
    clearTimeout(episode.timerHandle);
    episode.timerHandle = null;
    episode.timerGeneration = null;
  }
  episode.wakeTimer = null;
};

/**
 * Discards a pending retry timer and completes its wait, so the episode loop reaches its stale check
 * and ends instead of staying in flight forever (which would defer every later trigger behind it).
 * Call after invalidating the generation or setting `stopped`.
 */
export const discardTimerAndFinishWait = (episode: EpisodeState): void => {
  const wake = episode.wakeTimer;
  clearTimer(episode);
  wake?.();
};

/** Wake an active episode after a notification that may have settled its pending mutation. */
export const requestImmediateReconciliationRetry = (sessionId: SessionId): boolean => {
  const episode = episodes.get(sessionId);
  if (!episode || episode.stopped || !episode.inFlight) return false;
  if (episode.wakeTimer) {
    const wake = episode.wakeTimer;
    clearTimer(episode);
    wake();
  } else {
    episode.retryRequested = true;
  }
  return true;
};

const isStale = (episode: EpisodeState, generation: number): boolean =>
  episode.stopped || episode.generation !== generation;

export const emitOutcome = (
  episode: EpisodeState,
  options: RuntimeReconciliationFacadeOptions,
  outcome: ReconciliationOutcome,
): void => {
  options.onOutcome?.(outcome);
  if (episode.deferredTrigger !== null) return;
  const joiners = episode.deferredOutcomeJoiners;
  episode.deferredOutcomeJoiners = [];
  for (const joiner of joiners) {
    joiner(outcome);
  }
};

export const emitCancellationIfStale = (
  episode: EpisodeState,
  generation: number,
  options: RuntimeReconciliationFacadeOptions,
): boolean => {
  if (!isStale(episode, generation)) return false;
  emitOutcome(episode, options, { kind: "owner-cancelled", reason: episode.stopped ? "stopped" : "stale-generation" });
  return true;
};

/**
 * Registers a caller-local lease for a request that is currently the episode's primary starter,
 * timer-wake caller, or latest deferred trigger. Query abort releases only this lease; it never
 * reaches for `stopped`, which stays reserved for lifecycle hard cancel.
 */
export const acquireCallerLease = (episode: EpisodeState): CallerLease => {
  const lease: CallerLease = Symbol("reconciliation-caller-lease");
  episode.activeCallerLeases.add(lease);
  return lease;
};

/**
 * Registers `reason`/`options` as the episode's latest deferred trigger under a fresh lease. A
 * previously registered deferred trigger is superseded (only the latest one runs), so its lease is
 * released here rather than left held by a caller role it no longer occupies.
 */
export const setDeferredTrigger = (
  episode: EpisodeState,
  reason: ReconciliationTriggerReason,
  options: RuntimeReconciliationFacadeOptions,
): CallerLease => {
  const previousLease = episode.deferredLease;
  episode.deferredTrigger = reason;
  episode.deferredOptions = options;
  const lease = acquireCallerLease(episode);
  episode.deferredLease = lease;
  if (previousLease !== null) releaseCallerLease(episode, previousLease);
  return lease;
};

/**
 * Releases one caller's lease. If active leases remain, the episode (transport, retry timer,
 * deferred trigger, apply-owner reach) continues untouched. If this was the last lease, the
 * episode's current transport and pending retry timer are stopped and its generation is
 * invalidated so any in-flight settlement resolves as owner-cancelled instead of reaching the
 * apply owner - without setting `stopped`, so a later trigger can still start a fresh episode.
 */
export const releaseCallerLease = (episode: EpisodeState, lease: CallerLease): void => {
  if (!episode.activeCallerLeases.delete(lease)) return;
  if (episode.deferredLease === lease) {
    episode.deferredLease = null;
    episode.deferredTrigger = null;
    episode.deferredOptions = null;
  }
  if (episode.activeCallerLeases.size > 0) return;
  episode.transportAbortController?.abort();
  episode.deferredTrigger = null;
  episode.deferredOptions = null;
  episode.deferredLease = null;
  episode.retryRequested = false;
  episode.generation += 1;
  discardTimerAndFinishWait(episode);
};

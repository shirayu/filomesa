import { type SessionId, trustedReconciliationEpisodeGeneration } from "@/types/semantic-types.gen";
import { createRemotePresentationIdentity } from "../facade/remotePresentationContract";
import { chatSessionService } from "./chatSessionService";
import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import {
  MAX_RECONCILIATION_ATTEMPTS,
  type ReconciliationOutcome,
  runReconciliationAttempt,
} from "./runtimeReconciliationAttempt";
import { classifyAckOutcome } from "./runtimeReconciliationFacade.ack";
import type {
  ReconciliationTriggerReason,
  RuntimeReconciliationFacadeOptions,
} from "./runtimeReconciliationFacade.contract";
import {
  acquireCallerLease,
  type CallerLease,
  clearTimer,
  discardTimerAndFinishWait,
  type EpisodeState,
  emitCancellationIfStale,
  emitOutcome,
  episodes,
  getOrCreateEpisode,
  setDeferredTrigger,
} from "./runtimeReconciliationFacade.episode";
import {
  finishSessionMutationRecoveryProjection,
  resetRecoveryProjectionForTests,
  resumeSessionMutationRecoveryProjection,
  stallSessionMutationRecoveryProjection,
} from "./runtimeReconciliationFacade.projection";

export type { ReconciliationOutcome } from "./runtimeReconciliationAttempt";
export type { ReconciliationAckResult } from "./runtimeReconciliationFacade.ack";
export type {
  ReconciliationEpisodeState,
  ReconciliationTriggerReason,
  RuntimeReconciliationFacadeOptions,
} from "./runtimeReconciliationFacade.contract";
export type {
  RecoveryPresentationPhase,
  RecoveryPresentationSnapshot,
  RecoveryProjectionOutcome,
} from "./runtimeReconciliationFacade.projection";
export {
  clearSessionMutationRecoveryProjection,
  finishSessionMutationRecoveryProjection,
  getSessionMutationRecoverySnapshot,
  stallSessionMutationRecoveryProjection,
  startSessionMutationRecoveryProjection,
  subscribeSessionMutationRecovery,
} from "./runtimeReconciliationFacade.projection";

/**
 * Enqueues a trigger for the session's facade. In-flight triggers are replaced by
 * the latest one; a trigger arriving while a timer is pending cancels the timer and
 * wakes the same running episode to start its next attempt immediately without
 * resetting the attempt counter (no second transport loop is started).
 */
export const enqueueReconciliationTrigger = (
  sessionId: SessionId,
  reason: ReconciliationTriggerReason,
  options: RuntimeReconciliationFacadeOptions,
): void => {
  enqueueReconciliationTriggerWithLease(sessionId, reason, options);
};

/**
 * Same enqueue behavior as `enqueueReconciliationTrigger`, but also registers and returns a
 * caller-local lease at the exact point this call takes effect: waking a pending retry timer,
 * becoming the latest deferred trigger, or starting a fresh episode as its primary caller. Exported
 * for `runtimeReconciliationFacade.request.ts`, the request-scoped caller-lease API this internal
 * enqueue path backs.
 */
export const enqueueReconciliationTriggerWithLease = (
  sessionId: SessionId,
  reason: ReconciliationTriggerReason,
  options: RuntimeReconciliationFacadeOptions,
): CallerLease => {
  const episode = getOrCreateEpisode(sessionId);
  resumeSessionMutationRecoveryProjection(sessionId);
  if (episode.stopped) {
    episode.stopped = false;
  }
  if (episode.wakeTimer) {
    const wake = episode.wakeTimer;
    clearTimer(episode);
    const lease = acquireCallerLease(episode);
    wake();
    return lease;
  }
  if (episode.inFlight) {
    return setDeferredTrigger(episode, reason, options);
  }
  episode.generation += 1;
  const lease = acquireCallerLease(episode);
  startEpisode(sessionId, episode, options, episode.generation, reason);
  return lease;
};

/**
 * Stop/departure/unmount/new-stream/hidden abort: owner cancellation wins this turn over any other
 * event, and stops the episode regardless of how many caller leases are still active - unlike
 * `releaseCallerLease`, which only stops the episode once the last caller-local lease is gone.
 */
export const cancelReconciliation = (sessionId: SessionId): void => {
  stallSessionMutationRecoveryProjection(sessionId);
  const episode = episodes.get(sessionId);
  if (!episode) return;
  episode.stopped = true;
  episode.transportAbortController?.abort();
  episode.deferredTrigger = null;
  episode.deferredOptions = null;
  episode.deferredLease = null;
  episode.retryRequested = false;
  episode.activeCallerLeases.clear();
  episode.generation += 1;
  discardTimerAndFinishWait(episode);
};

// A stale result is discarded. It stalls the presentation only when the owner cancelled the episode;
// a result superseded by a newer request must not overwrite that request's in-progress state.
const stallIfCancelled = (sessionId: SessionId, episode: EpisodeState): void => {
  if (episode.stopped) stallSessionMutationRecoveryProjection(sessionId);
};

const startEpisode = (
  sessionId: SessionId,
  episode: EpisodeState,
  options: RuntimeReconciliationFacadeOptions,
  generation: number,
  reason: ReconciliationTriggerReason,
): void => {
  resumeSessionMutationRecoveryProjection(sessionId);
  const transportAbortController = new AbortController();
  episode.transportAbortController = transportAbortController;
  episode.inFlight = runEpisode(sessionId, episode, options, generation, reason, transportAbortController.signal)
    .catch(() => undefined)
    .finally(() => {
      if (episode.transportAbortController === transportAbortController) {
        episode.transportAbortController = null;
      }
      episode.inFlight = null;
      consumeDeferredTrigger(sessionId, episode);
    });
};

const consumeDeferredTrigger = (sessionId: SessionId, episode: EpisodeState): void => {
  if (episode.stopped) return;
  const deferred = episode.deferredTrigger;
  const deferredOptions = episode.deferredOptions;
  if (deferred === null || deferredOptions === null) return;
  // The deferred caller's lease carries over as the new episode's active caller lease: it is not
  // released here, since that request is still owed a settlement, only its slot changes from
  // "latest deferred trigger" to "the episode's active caller".
  episode.deferredTrigger = null;
  episode.deferredOptions = null;
  episode.deferredLease = null;
  clearTimer(episode);
  episode.generation += 1;
  startEpisode(sessionId, episode, deferredOptions, episode.generation, deferred);
};

const runEpisode = async (
  sessionId: SessionId,
  episode: EpisodeState,
  options: RuntimeReconciliationFacadeOptions,
  generation: number,
  reason: ReconciliationTriggerReason,
  transportSignal: AbortSignal,
): Promise<void> => {
  const fetch = options.fetch ?? chatSessionService.getRuntimeHistory;
  const now = options.now ?? Date.now;
  let previousDelayMs = 0;

  for (let attempt = 1; attempt <= MAX_RECONCILIATION_ATTEMPTS; attempt += 1) {
    if (emitCancellationIfStale(episode, generation, options)) {
      stallIfCancelled(sessionId, episode);
      return;
    }
    const outcome = await runReconciliationAttempt({
      attempt,
      fetch,
      now,
      previousDelayMs,
      sessionId,
      signal: transportSignal,
    });
    if (emitCancellationIfStale(episode, generation, options)) {
      stallIfCancelled(sessionId, episode);
      return;
    }
    if (outcome.result) {
      await deliverResult(sessionId, episode, generation, reason, outcome.result, options);
      return;
    }
    previousDelayMs = outcome.delayMs;
    await scheduleNextAttempt(episode, options, generation, previousDelayMs);
  }
};

const scheduleNextAttempt = (
  episode: EpisodeState,
  options: RuntimeReconciliationFacadeOptions,
  generation: number,
  delayMs: number,
): Promise<void> => {
  // A trigger that arrived while the transport attempt was still in flight could not wake a
  // timer yet. Once that attempt reports an unsettled snapshot, the latest trigger is the
  // invalidation that prompted the retry and must take effect immediately; otherwise its caller
  // can remain behind the old lease deadline even though the mutation has already settled.
  if (episode.deferredTrigger !== null) return Promise.resolve();
  if (episode.retryRequested) {
    episode.retryRequested = false;
    return Promise.resolve();
  }
  const sleep = options.sleep;
  if (sleep) return sleep(delayMs);
  return new Promise((resolve) => {
    episode.timerGeneration = generation;
    episode.wakeTimer = resolve;
    episode.timerHandle = setTimeout(() => {
      episode.timerHandle = null;
      episode.timerGeneration = null;
      episode.wakeTimer = null;
      resolve();
    }, delayMs);
  });
};

const deliverResult = async (
  sessionId: SessionId,
  episode: EpisodeState,
  generation: number,
  reason: ReconciliationTriggerReason,
  result: ReconciliationOutcome,
  options: RuntimeReconciliationFacadeOptions,
): Promise<void> => {
  if (result.kind !== "settled") {
    finishSessionMutationRecoveryProjection(sessionId, {
      kind: "terminal",
      outcome: result,
    });
    emitOutcome(episode, options, result);
    return;
  }
  if (emitCancellationIfStale(episode, generation, options)) {
    stallIfCancelled(sessionId, episode);
    return;
  }
  const context: RuntimeHistoryApplyContext = {
    reconciliationTriggerReason: reason,
    settledIdentity: createRemotePresentationIdentity(result.payload),
    episodeGeneration: trustedReconciliationEpisodeGeneration(generation),
  };
  const ack = await options.apply(result.payload, context);
  if (emitCancellationIfStale(episode, generation, options)) {
    stallIfCancelled(sessionId, episode);
    return;
  }
  const nonAcceptOutcome = classifyAckOutcome(ack, context);
  if (nonAcceptOutcome) {
    if (nonAcceptOutcome.kind === "terminal-handoff") {
      finishSessionMutationRecoveryProjection(sessionId, {
        kind: "terminal",
        outcome: nonAcceptOutcome,
      });
    } else if (episode.deferredTrigger === null) {
      // A deferred trigger starts the next episode right away, so the presentation stays in progress.
      stallSessionMutationRecoveryProjection(sessionId);
    }
    emitOutcome(episode, options, nonAcceptOutcome);
    return;
  }
  if (ack.accepted && ack.disposition === "pending") {
    finishSessionMutationRecoveryProjection(sessionId, {
      kind: "accepted-pending",
      acknowledgment: ack,
    });
  } else {
    finishSessionMutationRecoveryProjection(sessionId, {
      kind: "accepted-applied",
      acknowledgment: ack,
    });
  }
  episode.lastAppliedGeneration = generation;
  emitOutcome(episode, options, result);
};

export const resetRuntimeReconciliationFacadeForTests = (): void => {
  for (const episode of episodes.values()) {
    episode.transportAbortController?.abort();
    clearTimer(episode);
  }
  episodes.clear();
  resetRecoveryProjectionForTests();
};

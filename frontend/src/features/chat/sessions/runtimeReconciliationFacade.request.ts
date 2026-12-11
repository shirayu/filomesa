import type { SessionId } from "@/types/semantic-types.gen";
import type { ReconciliationOutcome } from "./runtimeReconciliationAttempt";
import {
  enqueueReconciliationTriggerWithLease,
  type ReconciliationTriggerReason,
  type RuntimeReconciliationFacadeOptions,
  stallSessionMutationRecoveryProjection,
} from "./runtimeReconciliationFacade";
import { getOrCreateEpisode, releaseCallerLease } from "./runtimeReconciliationFacade.episode";

/**
 * Requests the session's current reconciliation outcome and resolves with it, for
 * callers (e.g. a React Query queryFn) that need one result per call instead of a
 * fire-and-forget subscription. A caller arriving while a transport is in flight
 * requests the one latest trailing episode and resolves from that episode, while
 * a caller arriving idle (or with a pending timer) starts (or immediately re-runs)
 * the episode itself. The facade still owns at most one transport at a time.
 */
export const runReconciliationTrigger = (
  sessionId: SessionId,
  reason: ReconciliationTriggerReason,
  options: RuntimeReconciliationFacadeOptions,
): Promise<ReconciliationOutcome> => runReconciliationTriggerRequest(sessionId, reason, options).outcome;

export interface ReconciliationTriggerRequest {
  outcome: Promise<ReconciliationOutcome>;
  /**
   * Releases only this request's caller-local lease (primary starter, timer-wake caller, or
   * current latest deferred trigger). If other caller leases remain on the episode, it continues
   * unaffected; if this was the last one, the episode's transport, retry timer, deferred trigger,
   * and apply-owner reach stop, and this request's own `outcome` resolves as owner-cancelled.
   * Idempotent: a second call after the request has already settled is a no-op.
   */
  cancel: () => void;
}

/**
 * Same contract as `runReconciliationTrigger`, but also returns a `cancel` handle scoped to this
 * one request's caller-local lease, for callers (the chat history query's `AbortSignal`) that need
 * to release their own participation without forcing session-wide lifecycle hard cancel.
 */
export const runReconciliationTriggerRequest = (
  sessionId: SessionId,
  reason: ReconciliationTriggerReason,
  options: RuntimeReconciliationFacadeOptions,
): ReconciliationTriggerRequest => {
  const episode = getOrCreateEpisode(sessionId);
  let settled = false;
  let resolveOutcome: (result: ReconciliationOutcome) => void = () => undefined;
  const outcome = new Promise<ReconciliationOutcome>((resolve) => {
    resolveOutcome = resolve;
  });
  const settleAndResolve = (result: ReconciliationOutcome): void => {
    settled = true;
    releaseCallerLease(episode, lease);
    resolveOutcome(result);
  };

  let joiner: ((outcome: ReconciliationOutcome) => void) | null = null;
  const lease =
    episode.inFlight && !episode.stopped
      ? (() => {
          joiner = settleAndResolve;
          episode.deferredOutcomeJoiners.push(joiner);
          return enqueueReconciliationTriggerWithLease(sessionId, reason, options);
        })()
      : enqueueReconciliationTriggerWithLease(sessionId, reason, {
          ...options,
          onOutcome: (result) => {
            options.onOutcome?.(result);
            settleAndResolve(result);
          },
        });

  return {
    outcome,
    cancel: () => {
      if (settled) return;
      settled = true;
      releaseCallerLease(episode, lease);
      // The last caller leaving aborts the episode's transport, so nothing is loading any more.
      if (episode.activeCallerLeases.size === 0) stallSessionMutationRecoveryProjection(sessionId);
      if (joiner) {
        const index = episode.deferredOutcomeJoiners.indexOf(joiner);
        if (index !== -1) episode.deferredOutcomeJoiners.splice(index, 1);
      }
      resolveOutcome({ kind: "owner-cancelled", reason: "stale-generation" });
    },
  };
};

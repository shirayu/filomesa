import type { SessionId } from "@/types/semantic-types.gen";
import type { ReconciliationOutcome } from "./runtimeReconciliationAttempt";
import type { ReconciliationAckResult } from "./runtimeReconciliationFacade.ack";
import type { ReconciliationTriggerReason } from "./runtimeReconciliationFacade.contract";

export interface RecoveryPresentationSnapshot {
  readonly state: "recovering";
  readonly sessionId: SessionId;
  readonly triggerReason: ReconciliationTriggerReason;
  readonly phase: RecoveryPresentationPhase;
}

/** `stalled`: no recovery is running for the session, but the mutation gate is still closed. */
export type RecoveryPresentationPhase = "in-progress" | "stalled";

export type RecoveryProjectionOutcome =
  | { readonly kind: "accepted-applied"; readonly acknowledgment: ReconciliationAckResult }
  | { readonly kind: "accepted-pending"; readonly acknowledgment: ReconciliationAckResult }
  | { readonly kind: "terminal"; readonly outcome: ReconciliationOutcome };

const recoverySnapshots = new Map<SessionId, RecoveryPresentationSnapshot>();
const recoverySnapshotListeners = new Map<SessionId, Set<() => void>>();

const notifyRecoverySnapshot = (sessionId: SessionId): void => {
  for (const listener of recoverySnapshotListeners.get(sessionId) ?? []) listener();
};

export const getSessionMutationRecoverySnapshot = (sessionId?: SessionId): RecoveryPresentationSnapshot | null =>
  (sessionId && recoverySnapshots.get(sessionId)) ?? null;

export const subscribeSessionMutationRecovery = (sessionId: SessionId, listener: () => void): (() => void) => {
  const listeners = recoverySnapshotListeners.get(sessionId) ?? new Set();
  listeners.add(listener);
  recoverySnapshotListeners.set(sessionId, listeners);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) recoverySnapshotListeners.delete(sessionId);
  };
};

export const startSessionMutationRecoveryProjection = (
  sessionId: SessionId,
  triggerReason: ReconciliationTriggerReason,
): void => {
  const current = recoverySnapshots.get(sessionId);
  if (current?.triggerReason === triggerReason && current.phase === "in-progress") return;
  recoverySnapshots.set(sessionId, {
    state: "recovering",
    sessionId,
    triggerReason,
    phase: "in-progress",
  });
  notifyRecoverySnapshot(sessionId);
};

export const finishSessionMutationRecoveryProjection = (
  sessionId: SessionId,
  _outcome: RecoveryProjectionOutcome,
): void => {
  if (!recoverySnapshots.delete(sessionId)) return;
  notifyRecoverySnapshot(sessionId);
};

const setPhase = (sessionId: SessionId, phase: RecoveryPresentationPhase): void => {
  const current = recoverySnapshots.get(sessionId);
  if (!current || current.phase === phase) return;
  recoverySnapshots.set(sessionId, { ...current, phase });
  notifyRecoverySnapshot(sessionId);
};

/** The recovery ended without a terminal outcome; the gate stays closed, so keep the snapshot but mark it stalled. */
export const stallSessionMutationRecoveryProjection = (sessionId: SessionId): void => {
  setPhase(sessionId, "stalled");
};

/** A new recovery request was accepted for a session whose snapshot was stalled. */
export const resumeSessionMutationRecoveryProjection = (sessionId: SessionId): void => {
  setPhase(sessionId, "in-progress");
};

/** The session is gone, so no presentation may outlive it. */
export const clearSessionMutationRecoveryProjection = (sessionId: SessionId): void => {
  if (!recoverySnapshots.delete(sessionId)) return;
  notifyRecoverySnapshot(sessionId);
};

export const resetRecoveryProjectionForTests = (): void => {
  recoverySnapshots.clear();
  recoverySnapshotListeners.clear();
};

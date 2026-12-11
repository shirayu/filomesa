import type { SessionId } from "@/types/semantic-types.gen";
import { isPersistedMutationGateClosed } from "./runtimeReconciliationUpgradeOwner";

/**
 * Per-session persisted mutation queue, split out of `chatSaveCoordinator.ts` by responsibility
 * (in-flight/idle bookkeeping vs. revision state). `chatSaveCoordinator.ts` owns the revision map
 * and calls `enqueuePersistedSessionTask` to serialize its persisted operations through this queue.
 */

export class PersistedMutationGateClosedError extends Error {
  constructor() {
    super("Persisted mutation gate is closed after a runtime upgrade-required handoff");
    this.name = "PersistedMutationGateClosedError";
  }
}

const persistedMutationQueues = new Map<SessionId, Promise<void>>();

export const enqueuePersistedSessionTask = <T>(sessionId: SessionId, task: () => Promise<T>): Promise<T> => {
  if (isPersistedMutationGateClosed()) {
    return Promise.reject(new PersistedMutationGateClosedError());
  }
  const previous = persistedMutationQueues.get(sessionId);
  const result = previous ? previous.catch(() => undefined).then(task) : task();
  const tail = result.then(
    () => undefined,
    () => undefined,
  );
  persistedMutationQueues.set(sessionId, tail);
  void tail.then(() => {
    if (persistedMutationQueues.get(sessionId) === tail) {
      persistedMutationQueues.delete(sessionId);
    }
  });
  return result;
};

/**
 * True while a persisted mutation or persisted stream start is in flight for the session (queued
 * or running through `enqueuePersistedSessionTask`). This is the "in-flight persisted mutation"
 * unsafe reason the remote presentation safety gate reads: distinct from the mutation gate
 * (`isSessionMutationGateClosed`), which reflects a closed window awaiting canonical recovery
 * rather than a request actually in flight right now.
 */
export const isPersistedMutationInFlight = (sessionId: SessionId): boolean => persistedMutationQueues.has(sessionId);

/**
 * Resolves once the session's persisted mutation queue is idle, immediately if it already is.
 * A 409 conflict closes the gate while its own failed task is still the queue's tail (the tail is
 * only removed after `enqueuePersistedSessionTask`'s returned promise settles, which happens after
 * the gate-closed listener runs). Canonical recovery must not start until that tail is idle, or the
 * settled runtime-history response arrives while the safety gate still observes an in-flight
 * persisted mutation and never reaches accepted apply.
 */
export const waitForPersistedMutationIdle = (sessionId: SessionId): Promise<void> => {
  const tail = persistedMutationQueues.get(sessionId);
  if (!tail) {
    return Promise.resolve();
  }
  return tail.then(() => waitForPersistedMutationIdle(sessionId));
};

export const resetPersistedMutationQueueForTest = (): void => {
  persistedMutationQueues.clear();
};

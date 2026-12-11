import { CHAT_ERROR_CODE } from "@/types/api/contracts.gen";
import { isBackendResponseError, parseErrorCode } from "@/types/errors";
import type { SessionId } from "@/types/semantic-types.gen";
import type { ReconciliationTriggerReason } from "./runtimeReconciliationFacade";

/**
 * Session-scoped persisted-mutation gate primitives, split out of `chatSaveCoordinator.ts` by
 * responsibility (gate open/close state vs. revision queue/commit). A cross-tab change hint or a
 * 409 conflict closes the gate for a session; only a settled runtime history accepted apply
 * reopens it (revision freshness contract). `chatSaveCoordinator.ts` owns calling `closeGate`/`reopenGate`
 * alongside its own revision-map mutation so both stay atomic from callers' perspective.
 */

const closedMutationGates = new Set<SessionId>();

export const SESSION_MUTATION_AVAILABILITY = {
  AVAILABLE: "available",
  CANONICAL_UPDATE_REQUIRED: "canonical-update-required",
} as const;

export type SessionMutationAvailability =
  (typeof SESSION_MUTATION_AVAILABILITY)[keyof typeof SESSION_MUTATION_AVAILABILITY];

type SessionMutationAvailabilityListener = () => void;
const sessionMutationAvailabilityListeners = new Map<SessionId, Set<SessionMutationAvailabilityListener>>();

export interface SessionMutationGateClosedContext {
  readonly reconciliationTriggerReason?: ReconciliationTriggerReason;
}

export type SessionMutationGateClosedListener = (
  sessionId: SessionId,
  context?: SessionMutationGateClosedContext,
) => void | Promise<void>;
const sessionMutationGateClosedListeners = new Set<SessionMutationGateClosedListener>();
const latestCloseEffects = new Map<SessionId, Promise<void>>();

/**
 * App-global owner (registered once by the presentation layer, which holds the QueryClient) for
 * starting the targeted canonical recovery a gate close requires. This module has no QueryClient
 * access, so it notifies instead of triggering the refetch directly.
 */
export const registerSessionMutationGateClosedListener = (
  listener: SessionMutationGateClosedListener,
): (() => void) => {
  sessionMutationGateClosedListeners.add(listener);
  return () => {
    sessionMutationGateClosedListeners.delete(listener);
  };
};

export const isSessionMutationGateClosed = (sessionId: SessionId): boolean => closedMutationGates.has(sessionId);

export const getSessionMutationAvailabilitySnapshot = (sessionId?: SessionId): SessionMutationAvailability =>
  sessionId && closedMutationGates.has(sessionId)
    ? SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED
    : SESSION_MUTATION_AVAILABILITY.AVAILABLE;

export const subscribeSessionMutationAvailability = (
  sessionId: SessionId,
  listener: SessionMutationAvailabilityListener,
): (() => void) => {
  const listeners = sessionMutationAvailabilityListeners.get(sessionId) ?? new Set();
  listeners.add(listener);
  sessionMutationAvailabilityListeners.set(sessionId, listeners);
  return () => {
    listeners.delete(listener);
    if (listeners.size === 0) sessionMutationAvailabilityListeners.delete(sessionId);
  };
};

const publishSessionMutationAvailability = (sessionId: SessionId): void => {
  for (const listener of sessionMutationAvailabilityListeners.get(sessionId) ?? []) listener();
};

/** Closes the gate for a session and notifies listeners. Does not touch the revision map itself. */
export const closeGate = (sessionId: SessionId, context?: SessionMutationGateClosedContext): void => {
  const availabilityChanged = !closedMutationGates.has(sessionId);
  closedMutationGates.add(sessionId);
  if (availabilityChanged) publishSessionMutationAvailability(sessionId);
  const effects: Promise<void>[] = [];
  for (const listener of sessionMutationGateClosedListeners) {
    try {
      effects.push(Promise.resolve(listener(sessionId, context)));
    } catch (error) {
      effects.push(Promise.reject(error));
    }
  }
  latestCloseEffects.set(
    sessionId,
    Promise.allSettled(effects).then(() => undefined),
  );
};

/** Resolves after the listeners started by the latest close have finished their recovery handoff. */
export const waitForSessionMutationGateCloseEffects = (sessionId: SessionId): Promise<void> =>
  latestCloseEffects.get(sessionId) ?? Promise.resolve();

/** Reopens the gate for a session. Does not touch the revision map itself. */
export const reopenGate = (sessionId: SessionId): void => {
  if (closedMutationGates.delete(sessionId)) publishSessionMutationAvailability(sessionId);
};

export class SessionMutationGateClosedError extends Error {
  constructor(sessionId: SessionId) {
    super(`Persisted mutation gate is closed for session ${sessionId} until canonical recovery completes`);
    this.name = "SessionMutationGateClosedError";
  }
}

/** Throws SessionMutationGateClosedError if the session's gate is closed; no-op otherwise. */
export const requireGateOpen = (sessionId: SessionId): void => {
  if (closedMutationGates.has(sessionId)) {
    throw new SessionMutationGateClosedError(sessionId);
  }
};

const getErrorCode = (error: unknown): string | null => {
  if (isBackendResponseError(error)) {
    return error.response.error_code;
  }
  if (!error || typeof error !== "object") {
    return null;
  }
  const candidate = error as Record<string, unknown>;
  const directCode = parseErrorCode(candidate.error_code);
  if (directCode) {
    return directCode;
  }
  const streamingCode = parseErrorCode(candidate.errorCode);
  if (streamingCode) {
    return streamingCode;
  }
  return null;
};

/**
 * True for a 409 session-revision-conflict error from a persisted mutation or stream. The sole
 * owner of this closed-vocabulary check so both the persisted-mutation gate here and stream
 * failure classification (`useChatStreaming.streamFailureClassification.ts`) agree on it.
 */
export const isSessionRevisionConflictError = (error: unknown): boolean =>
  getErrorCode(error) === CHAT_ERROR_CODE.SESSION_REVISION_CONFLICT;

export const resetSessionMutationGateForTest = (): void => {
  const closedSessionIds = [...closedMutationGates];
  closedMutationGates.clear();
  latestCloseEffects.clear();
  for (const sessionId of closedSessionIds) publishSessionMutationAvailability(sessionId);
};

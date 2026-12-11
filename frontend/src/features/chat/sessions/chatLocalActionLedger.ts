import type { DurableActionKind } from "@/types/api/contracts.gen";
import type { ActionId, SessionId } from "@/types/semantic-types.gen";

/**
 * Tab-local (in-memory, non-persistent) ledger of action IDs this tab admitted through its own
 * stream control frames. It is the sole local-proof evidence the presentation origin classifier
 * may consume, alongside the backend's owner-scoped action cause. It is never persisted to
 * storage and never published across tabs: see `docs/cross-cutting/multi-tab/events.md`.
 *
 * Lifecycle: an entry is created when a production caller (send/edit-submit/resend/regenerate/
 * continue/Stop) admits a stream control frame, and is removed only by an explicit terminal event
 * (accepted settlement match, definitive failure, session departure, or bounded cleanup from a
 * newer local action in the same session). A transient response loss (network drop, tab kept
 * mounted) must not clear the entry; only page reload does, because that is a fresh in-memory
 * ledger by design (initial hydration state is not local-provable).
 */
export type LocalActionLedgerEntryState = "in-flight" | "awaiting-settlement";

export interface LocalActionLedgerEntry {
  readonly sessionId: SessionId;
  readonly actionId: ActionId;
  readonly actionKind: DurableActionKind;
  readonly state: LocalActionLedgerEntryState;
  readonly localEpisodeSequence: number;
}

let episodeSequenceCounter = 0;
const ledgerBySession = new Map<SessionId, LocalActionLedgerEntry>();

/**
 * Registers (or re-registers) the action ID admitted by this tab's own stream control frame for
 * the given session. A new admission bounded-cleans up any older entry for the same session: only
 * one in-flight/awaiting-settlement local episode per session is tracked, matching the production
 * invariant that a session has at most one active durable action at a time.
 */
export const registerLocalAction = (sessionId: SessionId, actionId: ActionId, actionKind: DurableActionKind): void => {
  episodeSequenceCounter += 1;
  ledgerBySession.set(sessionId, {
    sessionId,
    actionId,
    actionKind,
    state: "in-flight",
    localEpisodeSequence: episodeSequenceCounter,
  });
};

/**
 * Marks the currently tracked local action for a session as awaiting its durable terminal
 * settlement. Used by Stop so the entry survives past local stream teardown (which otherwise
 * clears unrelated local-only stream state) until the accepted settlement is observed.
 */
export const markLocalActionAwaitingSettlement = (sessionId: SessionId, actionId: ActionId): void => {
  const entry = ledgerBySession.get(sessionId);
  if (entry === undefined || entry.actionId !== actionId) return;
  ledgerBySession.set(sessionId, { ...entry, state: "awaiting-settlement" });
};

/** Removes the ledger entry only if it still matches the given action ID (idempotent no-op otherwise). */
const clearMatchingLocalAction = (sessionId: SessionId, actionId: ActionId): void => {
  const entry = ledgerBySession.get(sessionId);
  if (entry === undefined || entry.actionId !== actionId) return;
  ledgerBySession.delete(sessionId);
};

/** A durable terminal settlement matching this local action has been observed: clear it. */
export const clearLocalActionOnAcceptedSettlement = (sessionId: SessionId, actionId: ActionId): void => {
  clearMatchingLocalAction(sessionId, actionId);
};

/** A definitive failure (not a transient/retryable one) for this local action: clear it. */
export const clearLocalActionOnDefinitiveFailure = (sessionId: SessionId, actionId: ActionId): void => {
  clearMatchingLocalAction(sessionId, actionId);
};

/** Session departure (session switch, chat cleared, tab navigated away): clear this session's ledger. */
export const clearLocalActionLedgerForSession = (sessionId: SessionId): void => {
  ledgerBySession.delete(sessionId);
};

export interface LocalActionCauseCandidate {
  readonly actionId: ActionId;
  readonly actionKind: DurableActionKind;
}

/**
 * True only when the ledger holds an entry for this exact session and action ID (and, as a
 * consistency check, the same action kind). Any mismatch -- wrong session, wrong/stale action ID,
 * or no entry at all -- returns false; the classifier must treat that as unproven, never as
 * evidence of a remote origin.
 */
export const hasMatchingLocalAction = (sessionId: SessionId, cause: LocalActionCauseCandidate): boolean => {
  const entry = ledgerBySession.get(sessionId);
  if (entry === undefined) return false;
  return entry.actionId === cause.actionId && entry.actionKind === cause.actionKind;
};

/** Whether this tab has ever admitted a local action for the session (used for initial-hydration detection). */
export const hasAnyLocalActionHistoryForSession = (sessionId: SessionId): boolean => ledgerBySession.has(sessionId);

export const resetLocalActionLedgerForTests = (): void => {
  ledgerBySession.clear();
  episodeSequenceCounter = 0;
};

export const getLocalActionLedgerEntryForTests = (sessionId: SessionId): LocalActionLedgerEntry | undefined =>
  ledgerBySession.get(sessionId);

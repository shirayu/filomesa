import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import {
  compareAcceptedRemotePresentationIdentity,
  isRemotePresentationPendingProvenance,
  type RemotePresentationIdentity,
  type RemotePresentationProvenance,
} from "./remotePresentationContract";
import type { RemotePresentationDebugInfo } from "./remotePresentationDebug";
import type { RemotePresentationDisplayHint } from "./remotePresentationGraphShape";
import { classifySessionIdentityTransition } from "./useChatPageEffects.helpers";

/**
 * Tab-local, non-persistent snapshot of the latest settled runtime history that safety-gated as
 * pending. Never published as a cross-tab event; the indicator's only source of truth is this
 * settled-snapshot comparison. Apply wiring belongs to the accepted-apply integration; this hook
 * only produces and clears the identity.
 */
export interface PendingRemotePresentationSnapshot {
  readonly sessionId: SessionId;
  readonly identity: RemotePresentationIdentity;
  readonly latestLeafId: MessageId | null;
  readonly provenance: RemotePresentationProvenance;
  readonly displayHint: RemotePresentationDisplayHint;
  readonly debugInfo?: RemotePresentationDebugInfo;
}

/**
 * Settlement generation orders runtime-content changes. Session revision is the tie-breaker for
 * metadata-only changes, which advance the revision without advancing settlement generation.
 */
const isPendingSnapshotNewer = (
  incoming: PendingRemotePresentationSnapshot,
  current: PendingRemotePresentationSnapshot,
): boolean => {
  return compareAcceptedRemotePresentationIdentity(incoming.identity, current.identity) === "newer";
};

export interface PendingPresentationState {
  readonly sessionId: SessionId | undefined;
  readonly pendingSnapshot: PendingRemotePresentationSnapshot | null;
  readonly lastConvergedIdentity: RemotePresentationIdentity | null;
}

export const advanceToSession = (
  current: PendingPresentationState,
  sessionId: SessionId | undefined,
): PendingPresentationState => {
  // A promote (undefined -> id, first-save assignment) has no relationship to another session's
  // pending update to clear from; only a switch between two identities invalidates it.
  if (classifySessionIdentityTransition(current.sessionId, sessionId) === "switch") {
    return { sessionId, pendingSnapshot: null, lastConvergedIdentity: null };
  }
  return { ...current, sessionId };
};

export const selectPendingSnapshot = (
  { pendingSnapshot: current, lastConvergedIdentity }: PendingPresentationState,
  snapshot: PendingRemotePresentationSnapshot | null,
): PendingRemotePresentationSnapshot | null => {
  if (snapshot !== null && !isRemotePresentationPendingProvenance(snapshot.provenance)) {
    return current;
  }
  // A transport that completed just after an explicit apply may publish the same canonical
  // snapshot again. Convergence is authoritative for that identity, so its late duplicate
  // must not restore an indicator the user already consumed.
  if (
    snapshot !== null &&
    lastConvergedIdentity !== null &&
    compareAcceptedRemotePresentationIdentity(snapshot.identity, lastConvergedIdentity) === "accepted"
  ) {
    return current;
  }
  if (snapshot === null || current === null) {
    return snapshot;
  }
  // A stale response must not overwrite a newer pending snapshot that already superseded it.
  // Generation is the runtime-content clock; revision resolves same-generation metadata-only
  // updates such as title changes.
  return isPendingSnapshotNewer(snapshot, current) ? snapshot : current;
};

/** Records the converged identity, returning `current` unchanged when there is nothing to record. */
export const convergePendingSnapshot = (
  current: PendingPresentationState,
  appliedIdentity: RemotePresentationIdentity,
): PendingPresentationState => {
  const isConverged = (identity: RemotePresentationIdentity) =>
    compareAcceptedRemotePresentationIdentity(identity, appliedIdentity) === "accepted";
  const pendingSnapshot =
    current.pendingSnapshot !== null && isConverged(current.pendingSnapshot.identity) ? null : current.pendingSnapshot;
  const isRecorded = current.lastConvergedIdentity !== null && isConverged(current.lastConvergedIdentity);
  return isRecorded && pendingSnapshot === current.pendingSnapshot
    ? current
    : { ...current, pendingSnapshot, lastConvergedIdentity: appliedIdentity };
};

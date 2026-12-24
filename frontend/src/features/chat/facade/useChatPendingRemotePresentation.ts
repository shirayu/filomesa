import { useCallback, useEffect, useMemo, useState } from "react";
import { isPersistedMutationInFlight } from "@/features/chat/sessions/chatSaveCoordinator";
import type { Message } from "@/types/chat";
import type { ChatBoundaryKey, MessageId, SessionId } from "@/types/semantic-types.gen";
import { buildChatTreeFromApiMessages } from "../messages/tree/builders";
import { findLatestLeafId } from "../messages/tree/selectors/traversal";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import {
  compareAcceptedRemotePresentationIdentity,
  isRemotePresentationPendingProvenance,
  REMOTE_PRESENTATION_UNSAFE_REASON_KINDS,
  type RemotePresentationIdentity,
  type RemotePresentationOutcomeKind,
  type RemotePresentationProvenance,
  type RemotePresentationUnsafeReasonKind,
} from "./remotePresentationContract";
import type { RemotePresentationDebugInfo } from "./remotePresentationDebug";
import { evaluateRemotePresentationGate } from "./remotePresentationGate";
import {
  classifyRemotePresentationGraphShape,
  deriveRemotePresentationDisplayHint,
  type RemotePresentationDisplayHint,
} from "./remotePresentationGraphShape";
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

export interface EvaluateHistoryForPresentationInput {
  sessionId: SessionId;
  historyData: SettledSessionHistoryView;
  identity: RemotePresentationIdentity;
  activeMessageId: MessageId | null;
  isFollowing: boolean;
  isStreaming: boolean;
  boundaryKey: ChatBoundaryKey;
  dirtySaveBoundaryKeyRef: React.RefObject<ChatBoundaryKey | null>;
  hasMessageEditDraft: boolean;
  justFinishedAwaitingReconciliation: boolean;
  readonly provenance: RemotePresentationProvenance | undefined;
  readonly forcePending?: boolean;
  /** Pre-apply visible graph evidence. Undefined fails closed for remote graph replacement. */
  readonly visibleMessages: readonly Message[] | undefined;
}

const collectUnsafeReasons = ({
  isStreaming,
  sessionId,
  boundaryKey,
  dirtySaveBoundaryKeyRef,
  hasMessageEditDraft,
  justFinishedAwaitingReconciliation,
}: Pick<
  EvaluateHistoryForPresentationInput,
  | "isStreaming"
  | "sessionId"
  | "boundaryKey"
  | "dirtySaveBoundaryKeyRef"
  | "hasMessageEditDraft"
  | "justFinishedAwaitingReconciliation"
>): Set<RemotePresentationUnsafeReasonKind> => {
  const reasons = new Set<RemotePresentationUnsafeReasonKind>();
  if (isStreaming) {
    reasons.add("in-flight-stream");
  }
  if (isPersistedMutationInFlight(sessionId)) {
    reasons.add("in-flight-persisted-mutation");
  }
  if (dirtySaveBoundaryKeyRef.current === boundaryKey) {
    reasons.add("dirty-optimistic");
  }
  if (hasMessageEditDraft) {
    reasons.add("message-edit-draft");
  }
  if (justFinishedAwaitingReconciliation) {
    reasons.add("just-finished-awaiting-reconciliation");
  }
  return reasons;
};

/** Returns whether the settled snapshot must remain non-effect before any title-only shortcut. */
export const hasUnsafeHistoryForPresentation = (input: EvaluateHistoryForPresentationInput): boolean =>
  collectUnsafeReasons(input).size > 0;

/** Returns the stable first unsafe reason for the apply-result contract. */
export const getUnsafeHistoryForPresentationReasonKind = (
  input: EvaluateHistoryForPresentationInput,
): RemotePresentationUnsafeReasonKind | undefined => {
  const reasons = collectUnsafeReasons(input);
  return REMOTE_PRESENTATION_UNSAFE_REASON_KINDS.find((reason) => reasons.has(reason));
};

export interface RemotePresentationGateResult {
  readonly outcome: RemotePresentationOutcomeKind;
  readonly pendingSnapshot: PendingRemotePresentationSnapshot | null;
}

/**
 * Evaluates the safety gate for a newly received settled snapshot and, when the outcome is
 * not an immediate apply, produces the pending snapshot identity instead of letting the caller
 * apply it to the visible tree. Pure with respect to the visible tree: callers decide what to do
 * with the outcome.
 */
export const evaluateHistoryForPresentation = (
  input: EvaluateHistoryForPresentationInput,
): RemotePresentationGateResult => {
  const {
    sessionId,
    historyData,
    identity,
    activeMessageId,
    isFollowing,
    isStreaming,
    boundaryKey,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraft,
    justFinishedAwaitingReconciliation,
    provenance,
    forcePending = false,
    visibleMessages,
  } = input;
  if (!historyData.runtime_history) {
    return { outcome: "unsafe-non-effect-pending", pendingSnapshot: null };
  }
  if (!isRemotePresentationPendingProvenance(provenance)) {
    return { outcome: "unsafe-non-effect-pending", pendingSnapshot: null };
  }
  const latestLeafId = findLatestLeafId(buildChatTreeFromApiMessages(historyData.runtime_history.messages));
  const graphShape = classifyRemotePresentationGraphShape(
    visibleMessages,
    historyData.runtime_history.messages,
    activeMessageId,
  );
  const unsafeReasons = collectUnsafeReasons(input);
  const outcome = evaluateRemotePresentationGate({
    unsafeReasons,
    graphShape,
    scrollFollowing: isFollowing,
    forcePending,
  });
  if (outcome === "immediate-apply-no-indicator") {
    return { outcome, pendingSnapshot: null };
  }
  return {
    outcome,
    pendingSnapshot: {
      sessionId,
      identity,
      latestLeafId,
      provenance,
      displayHint: deriveRemotePresentationDisplayHint(
        visibleMessages,
        historyData.runtime_history.messages,
        activeMessageId,
      ),
      debugInfo: {
        outcome,
        unsafeReasonKinds: [...unsafeReasons],
        graphShape,
        isFollowing,
        isStreaming,
        hasPersistedMutationInFlight: isPersistedMutationInFlight(sessionId),
        hasDirtyOptimisticState: dirtySaveBoundaryKeyRef.current === boundaryKey,
        hasMessageEditDraft,
        justFinishedAwaitingReconciliation,
        provenance,
        revision: identity.revision,
        settlementGeneration: identity.settlementGeneration,
        selection: identity.selection,
      },
    },
  };
};

export interface UseChatPendingRemotePresentationParams {
  sessionId: SessionId | undefined;
}

export interface ChatPendingRemotePresentationState {
  pendingSnapshot: PendingRemotePresentationSnapshot | null;
  /** Sets the pending snapshot; called by the session-history sync path, never by UI directly. */
  setPendingSnapshot: (snapshot: PendingRemotePresentationSnapshot | null) => void;
  /** Clears the pending snapshot because the currently visible state has converged with it. */
  clearIfConverged: (appliedIdentity: RemotePresentationIdentity) => void;
}

interface PendingPresentationState {
  readonly sessionId: SessionId | undefined;
  readonly pendingSnapshot: PendingRemotePresentationSnapshot | null;
  readonly lastConvergedIdentity: RemotePresentationIdentity | null;
}

const advanceToSession = (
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

const selectPendingSnapshot = (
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

/**
 * Owns the tab-local pending remote-change snapshot: session-switch clears it (a new session has
 * no relationship to another session's pending update), and convergence to the same identity via
 * either a remote settle or this tab's own action clears it. Never persisted, never published as a
 * cross-tab event.
 */
export const useChatPendingRemotePresentation = ({
  sessionId,
}: UseChatPendingRemotePresentationParams): ChatPendingRemotePresentationState => {
  // State, not refs: React drops the updates of a discarded render, but not its ref writes.
  const [state, setState] = useState<PendingPresentationState>({
    sessionId,
    pendingSnapshot: null,
    lastConvergedIdentity: null,
  });
  const { pendingSnapshot } = state;

  if (state.sessionId !== sessionId) {
    setState(advanceToSession(state, sessionId));
  }

  const setPendingSnapshot = useCallback((snapshot: PendingRemotePresentationSnapshot | null) => {
    setState((current) => {
      const next = selectPendingSnapshot(current, snapshot);
      return next === current.pendingSnapshot ? current : { ...current, pendingSnapshot: next };
    });
  }, []);

  const clearIfConverged = useCallback((appliedIdentity: RemotePresentationIdentity) => {
    setState((current) => ({
      ...current,
      lastConvergedIdentity: appliedIdentity,
      pendingSnapshot:
        current.pendingSnapshot !== null &&
        compareAcceptedRemotePresentationIdentity(current.pendingSnapshot.identity, appliedIdentity) === "accepted"
          ? null
          : current.pendingSnapshot,
    }));
  }, []);

  useEffect(() => {
    if (sessionId === undefined && pendingSnapshot !== null) {
      setState((current) => ({ ...current, pendingSnapshot: null }));
    }
  }, [sessionId, pendingSnapshot]);

  return useMemo(
    () => ({ pendingSnapshot, setPendingSnapshot, clearIfConverged }),
    [clearIfConverged, pendingSnapshot, setPendingSnapshot],
  );
};

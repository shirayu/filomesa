import {
  REMOTE_PRESENTATION_PROVENANCE,
  type RemotePresentationIdentity,
  type RemotePresentationProvenance,
} from "./remotePresentationContract";
import type {
  ApplySettledHistoryOutcome,
  ApplySettledHistoryParams,
} from "./useChatPageEffects.sessionHistory.presentationGate";
import { evaluateHistoryForPresentation } from "./useChatPendingRemotePresentation";

export const applyRemotePresentationGate = (
  identity: RemotePresentationIdentity,
  presentationGateEnabled: boolean,
  params: ApplySettledHistoryParams,
  provenance: RemotePresentationProvenance = REMOTE_PRESENTATION_PROVENANCE.unknown,
  forcePending = false,
): ApplySettledHistoryOutcome | null => {
  const {
    sessionId,
    historyData,
    isLoading,
    boundaryKey,
    activeMessageId,
    visibleMessages,
    isFollowingRef,
    pendingRemotePresentation,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
    justFinishedAwaitingReconciliationRef,
  } = params;
  if (!presentationGateEnabled || !isFollowingRef || !pendingRemotePresentation) {
    return null;
  }
  const gateResult = evaluateHistoryForPresentation({
    sessionId,
    historyData,
    identity,
    activeMessageId,
    isFollowing: isFollowingRef.current,
    isStreaming: isLoading,
    boundaryKey,
    dirtySaveBoundaryKeyRef: dirtySaveBoundaryKeyRef ?? { current: null },
    hasMessageEditDraft: hasMessageEditDraftRef?.current ?? false,
    justFinishedAwaitingReconciliation: justFinishedAwaitingReconciliationRef?.current ?? false,
    provenance,
    forcePending,
    visibleMessages,
  });
  if (gateResult.outcome === "immediate-apply-no-indicator") {
    return null;
  }
  if (gateResult.pendingSnapshot === null) {
    return "non-effect";
  }
  pendingRemotePresentation.setPendingSnapshot(gateResult.pendingSnapshot);
  return "pending";
};

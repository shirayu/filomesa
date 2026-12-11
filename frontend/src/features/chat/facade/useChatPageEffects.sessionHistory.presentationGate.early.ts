import { buildChatTreeFromApiMessages } from "../messages/tree/builders";
import { findLatestLeafId } from "../messages/tree/selectors/traversal";
import { REMOTE_PRESENTATION_PROVENANCE, type RemotePresentationIdentity } from "./remotePresentationContract";
import { deriveRemotePresentationDisplayHint } from "./remotePresentationGraphShape";
import type {
  ApplySettledHistoryOutcome,
  ApplySettledHistoryParams,
} from "./useChatPageEffects.sessionHistory.presentationGate";

/**
 * Mirrors the render-driven sync's in-flight-stream guard: a settled snapshot arriving while
 * streaming must be handed to pending presentation instead of replacing optimistic messages.
 */
const guardVisibleStreamingApply = (
  nextIdentity: RemotePresentationIdentity,
  params: ApplySettledHistoryParams,
): ApplySettledHistoryOutcome | null => {
  const { sessionId, historyData, isLoading, activeMessageId, lastSyncedSessionKeyRef, visibleMessages } = params;
  if (!isLoading || (lastSyncedSessionKeyRef.current === null && visibleMessages === undefined)) {
    return null;
  }
  const { isFollowingRef, pendingRemotePresentation } = params;
  if (!isFollowingRef || !pendingRemotePresentation) {
    return "non-effect";
  }
  const latestLeafId = findLatestLeafId(buildChatTreeFromApiMessages(historyData.runtime_history.messages));
  pendingRemotePresentation.setPendingSnapshot({
    sessionId,
    identity: nextIdentity,
    latestLeafId,
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    displayHint: deriveRemotePresentationDisplayHint(
      visibleMessages,
      historyData.runtime_history.messages,
      activeMessageId,
    ),
  });
  return "pending";
};

/** Non-null return short-circuits `applySettledHistory` before gate evaluation. */
export const evaluateApplySettledHistoryEarlyOutcome = (
  nextIdentity: RemotePresentationIdentity,
  params: ApplySettledHistoryParams,
): ApplySettledHistoryOutcome | null => {
  if (
    params.historyData.runtime_history.revision === undefined ||
    params.historyData.runtime_history.settlement_generation === undefined
  ) {
    return "non-effect";
  }
  return guardVisibleStreamingApply(nextIdentity, params);
};

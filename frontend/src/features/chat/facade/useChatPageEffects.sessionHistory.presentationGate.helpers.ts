import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { Message } from "@/types/chat";
import type { ChatBoundaryKey, MessageId, SessionId } from "@/types/semantic-types.gen";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import type { RuntimeHistoryApplyContext } from "../sessions/runtimeHistoryApplyOwner";
import type { ReconciliationAppliedAck } from "../sessions/runtimeReconciliationFacade.ack";
import { REMOTE_PRESENTATION_PROVENANCE, type RemotePresentationIdentity } from "./remotePresentationContract";
import { hasRetainedPartialHistoryFallback } from "./remotePresentationGraphShape";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import { getTerminalSelectedLeaf } from "./useChatPageEffects.sessionHistory.graphLoad";
import type { ApplySettledHistoryParams } from "./useChatPageEffects.sessionHistory.presentationGate";
import {
  commitTitleOnlyEquivalence,
  isSettledHistoryEquivalent,
  type TitleOnlyEquivalenceParams,
} from "./useChatPageEffects.sessionHistory.titleOnlyEquivalence";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";
import { hasUnsafeHistoryForPresentation } from "./useChatPendingRemotePresentation";

/**
 * True when this settled snapshot should go through the presentation safety gate instead of
 * applying directly: only for a remote change layered on top of an already-visible tree, never for
 * this tab's own terminal reconciliation, first load, or in-flight same-tab active-id intent.
 */
const shouldGateThisSync = (
  historyData: SettledSessionHistoryView,
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>,
  pendingActiveMessageIdAfterDeleteRef: React.RefObject<MessageId | null | undefined>,
  preservedActiveMessageIdRef: React.RefObject<MessageId | null | undefined>,
  isFollowingRef: React.RefObject<boolean> | undefined,
  pendingRemotePresentation: ChatPendingRemotePresentationState | undefined,
  crossTabSessionChangeHints: React.RefObject<Map<SessionId, ChatSessionChangedMutation>> | undefined,
  visibleMessages: readonly Message[] | undefined,
): boolean => {
  if (!isFollowingRef || !pendingRemotePresentation) {
    return false;
  }
  const hasCrossTabSessionChangeHint = crossTabSessionChangeHints?.current.has(historyData.session.id) ?? false;
  // A remote mutation can carry terminal selection metadata from the tab that performed it. The
  // selection is only an exemption for this tab's own terminal reconciliation; a recorded
  // cross-tab hint must still pass the presentation gate so sibling branches remain pending.
  if (getTerminalSelectedLeaf(historyData) !== null && !hasCrossTabSessionChangeHint) {
    return false;
  }
  const hasVisibleHistory = (visibleMessages?.length ?? 0) > 0;
  const hasSessionSyncMark =
    lastSyncedSessionKeyRef.current?.kind === "session" &&
    lastSyncedSessionKeyRef.current.sessionId === historyData.session.id;
  // A cross-tab hint can arrive before the initial settled snapshot has committed its sync mark.
  // An already-visible tree is sufficient evidence that this is a remote replacement, while an
  // empty tree remains initial hydration and may apply directly.
  if (!hasSessionSyncMark && !(hasCrossTabSessionChangeHint && hasVisibleHistory)) {
    return false;
  }
  return (
    pendingActiveMessageIdAfterDeleteRef.current === undefined && preservedActiveMessageIdRef.current === undefined
  );
};

export const applySafeEquivalentHistory = (
  presentationGateEnabled: boolean,
  isFollowingRef: React.RefObject<boolean> | undefined,
  pendingRemotePresentation: ChatPendingRemotePresentationState | undefined,
  titleOnlyParams: TitleOnlyEquivalenceParams,
  historyData: SettledSessionHistoryView,
  nextIdentity: RemotePresentationIdentity,
  isLoading: boolean,
  boundaryKey: ChatBoundaryKey,
  dirtySaveBoundaryKeyRef: React.RefObject<ChatBoundaryKey | null> | undefined,
  hasMessageEditDraftRef: React.RefObject<boolean> | undefined,
  justFinishedAwaitingReconciliationRef: React.RefObject<boolean> | undefined,
  visibleMessages: readonly Message[] | undefined,
  finishTitleOnlyEquivalence: () => void,
  context: RuntimeHistoryApplyContext,
  ack: ReconciliationAppliedAck,
): boolean => {
  if (
    !presentationGateEnabled ||
    !isFollowingRef ||
    !pendingRemotePresentation ||
    !isSettledHistoryEquivalent(titleOnlyParams) ||
    hasUnsafeHistoryForPresentation({
      sessionId: titleOnlyParams.sessionId,
      historyData,
      identity: nextIdentity,
      activeMessageId: titleOnlyParams.activeMessageId,
      isFollowing: isFollowingRef.current,
      isStreaming: isLoading,
      boundaryKey,
      dirtySaveBoundaryKeyRef: dirtySaveBoundaryKeyRef ?? { current: null },
      hasMessageEditDraft: hasMessageEditDraftRef?.current ?? false,
      justFinishedAwaitingReconciliation: justFinishedAwaitingReconciliationRef?.current ?? false,
      provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
      visibleMessages,
    })
  ) {
    return false;
  }
  commitTitleOnlyEquivalence(titleOnlyParams, nextIdentity, context, ack);
  finishTitleOnlyEquivalence();
  return true;
};

/** Content preservation never overrides independent authoring and mutation safety. */
export const shouldDeferRetainedPartialHistory = (
  identity: RemotePresentationIdentity,
  params: ApplySettledHistoryParams,
): boolean => {
  if (!params.visibleMessages?.some((message) => message.localPartialFailure !== undefined)) return false;
  return (
    hasRetainedPartialHistoryFallback(params.visibleMessages, params.activeMessageId, params.historyData) ||
    hasUnsafeHistoryForPresentation({
      sessionId: params.sessionId,
      historyData: params.historyData,
      identity,
      activeMessageId: params.activeMessageId,
      isFollowing: params.isFollowingRef?.current ?? false,
      isStreaming: params.isLoading,
      boundaryKey: params.boundaryKey,
      dirtySaveBoundaryKeyRef: params.dirtySaveBoundaryKeyRef ?? { current: null },
      hasMessageEditDraft: params.hasMessageEditDraftRef?.current ?? false,
      justFinishedAwaitingReconciliation: params.justFinishedAwaitingReconciliationRef?.current ?? false,
      provenance: undefined,
      visibleMessages: params.visibleMessages,
    })
  );
};

/** Proven local completion loads canonical content rather than taking a no-load shortcut. */
export const shouldEnablePresentationGate = (
  params: ApplySettledHistoryParams,
  hasRetainedPartial: boolean,
  retainedPartialFallback: boolean,
): boolean =>
  retainedPartialFallback ||
  (!hasRetainedPartial &&
    shouldGateThisSync(
      params.historyData,
      params.lastSyncedSessionKeyRef,
      params.pendingActiveMessageIdAfterDeleteRef,
      params.preservedActiveMessageIdRef,
      params.isFollowingRef,
      params.pendingRemotePresentation,
      params.crossTabSessionChangeHints,
      params.visibleMessages,
    ));

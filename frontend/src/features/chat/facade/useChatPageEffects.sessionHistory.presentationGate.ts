import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { ChatBoundaryKey, MessageId, SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import type { RuntimeHistoryApplyContext } from "../sessions/runtimeHistoryApplyOwner";
import { createAppliedAck, isExactAppliedAck } from "../sessions/runtimeReconciliationFacade.ack";
import {
  areRemotePresentationIdentitiesEqual,
  type RemotePresentationIdentity,
  type RemotePresentationProvenance,
} from "./remotePresentationContract";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import { applyGraphHistoryLoad } from "./useChatPageEffects.sessionHistory.graphLoad";
import {
  commitLocalCanonicalHistoryPresentation,
  consumeSafeLocalCanonicalHistorySync,
} from "./useChatPageEffects.sessionHistory.localCanonicalSync";
import { evaluateApplySettledHistoryEarlyOutcome } from "./useChatPageEffects.sessionHistory.presentationGate.early";
import {
  applySafeEquivalentHistory,
  shouldDeferRetainedPartialHistory,
  shouldEnablePresentationGate,
} from "./useChatPageEffects.sessionHistory.presentationGate.helpers";
import { syncProvenanceForHistoryApply } from "./useChatPageEffects.sessionHistory.presentationGate.provenance";
import { applyRemotePresentationGate } from "./useChatPageEffects.sessionHistory.remoteGate";
import {
  commitSessionHistorySyncMark,
  type SessionHistorySyncMarkChangeHandler,
} from "./useChatPageEffects.sessionHistory.syncMark";
import {
  type TitleOnlyEquivalenceParams,
  tryApplyTitleOnlyEquivalence,
} from "./useChatPageEffects.sessionHistory.titleOnlyEquivalence";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";

export const sessionSyncMark = (
  sessionId: SessionId,
  identity: RemotePresentationIdentity,
  provenance: RemotePresentationProvenance,
): SessionHistorySyncMark => ({
  kind: "session",
  sessionId,
  identity,
  provenance,
});

export interface ApplySettledHistoryParams {
  sessionId: SessionId;
  historyData: SettledSessionHistoryView;
  isLoading: boolean;
  boundaryKey: ChatBoundaryKey;
  activeMessageId: MessageId | null;
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>;
  onSessionHistorySyncMarkChange?: SessionHistorySyncMarkChangeHandler;
  loadChatHistory: (messages: ChatMessageResponse[], activeId?: MessageId | null) => void;
  pendingActiveMessageIdAfterDeleteRef: React.RefObject<MessageId | null | undefined>;
  preservedActiveMessageIdRef: React.RefObject<MessageId | null | undefined>;
  crossTabSessionChangeHints?: React.RefObject<Map<SessionId, ChatSessionChangedMutation>>;
  visibleMessages?: Message[];
  lastAppliedSettlementGenerationRef?: React.RefObject<SettlementGeneration | null>;
  isFollowingRef?: React.RefObject<boolean>;
  justFinishedAwaitingReconciliationRef?: React.RefObject<boolean>;
  pendingRemotePresentation?: ChatPendingRemotePresentationState;
  dirtySaveBoundaryKeyRef?: React.RefObject<ChatBoundaryKey | null>;
  hasMessageEditDraftRef?: React.RefObject<boolean>;
}

/**
 * The observable outcome of one `applySettledHistory` call, for callers that need to know
 * synchronously whether this exact identity reached the visible tree, was handed off to pending
 * presentation for explicit apply, or had no effect (missing generation, or superseded before
 * commit) — without depending on a later render observing updated `pendingRemotePresentation` state.
 */
export type ApplySettledHistoryOutcome = "applied" | "pending" | "non-effect";

/** The gated apply-or-pend decision for one settled snapshot, run inside startTransition. */
export const applySettledHistory = (
  nextIdentity: RemotePresentationIdentity,
  params: ApplySettledHistoryParams,
  applyContext: RuntimeHistoryApplyContext,
): ApplySettledHistoryOutcome => {
  const {
    sessionId,
    historyData,
    isLoading,
    boundaryKey,
    activeMessageId,
    lastSyncedSessionKeyRef,
    onSessionHistorySyncMarkChange,
    loadChatHistory,
    pendingActiveMessageIdAfterDeleteRef,
    preservedActiveMessageIdRef,
    crossTabSessionChangeHints,
    visibleMessages,
    lastAppliedSettlementGenerationRef,
    isFollowingRef,
    justFinishedAwaitingReconciliationRef,
    pendingRemotePresentation,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
  } = params;

  // The runtime-history owner must establish the same payload/context proof before any visible
  // tree, pending-snapshot, sync-mark, or revision side effect can occur. The exact acceptance
  // port remains a second defense for the individual commit paths.
  if (!areRemotePresentationIdentitiesEqual(nextIdentity, applyContext.settledIdentity)) {
    return "non-effect";
  }
  const appliedAck = createAppliedAck(applyContext);
  if (!isExactAppliedAck(appliedAck, applyContext)) {
    return "non-effect";
  }

  const hasRetainedPartial = Boolean(visibleMessages?.some((message) => message.localPartialFailure !== undefined));
  const retainedPartialFallback = shouldDeferRetainedPartialHistory(nextIdentity, params);

  const earlyOutcome = retainedPartialFallback ? null : evaluateApplySettledHistoryEarlyOutcome(nextIdentity, params);
  if (earlyOutcome !== null) {
    return earlyOutcome;
  }

  const presentationGateEnabled = shouldEnablePresentationGate(params, hasRetainedPartial, retainedPartialFallback);
  const titleOnlyParams: TitleOnlyEquivalenceParams = {
    sessionId,
    historyData,
    crossTabSessionChangeHints,
    pendingActiveMessageIdAfterDeleteRef,
    visibleMessages,
    activeMessageId,
    previousSettlementGeneration: lastAppliedSettlementGenerationRef?.current,
  };
  const syncProvenance = syncProvenanceForHistoryApply(
    lastSyncedSessionKeyRef.current,
    historyData.session.id,
    historyData,
  );
  const finishTitleOnlyEquivalence = (): void => {
    commitSessionHistorySyncMark(
      lastSyncedSessionKeyRef,
      sessionSyncMark(sessionId, nextIdentity, syncProvenance),
      onSessionHistorySyncMarkChange,
    );
    if (lastAppliedSettlementGenerationRef) {
      lastAppliedSettlementGenerationRef.current = historyData.runtime_history.settlement_generation;
    }
    if (justFinishedAwaitingReconciliationRef) {
      justFinishedAwaitingReconciliationRef.current = false;
    }
    pendingRemotePresentation?.clearIfConverged(nextIdentity);
  };

  if (
    !hasRetainedPartial &&
    consumeSafeLocalCanonicalHistorySync(
      nextIdentity,
      {
        sessionId,
        historyData,
        isLoading,
        boundaryKey,
        activeMessageId,
        isFollowing: isFollowingRef?.current ?? false,
        visibleMessages,
        dirtySaveBoundaryKeyRef,
        hasMessageEditDraft: hasMessageEditDraftRef?.current ?? false,
        justFinishedAwaitingReconciliation: justFinishedAwaitingReconciliationRef?.current ?? false,
      },
      presentationGateEnabled,
    )
  ) {
    commitLocalCanonicalHistoryPresentation(
      sessionId,
      nextIdentity,
      {
        lastSyncedSessionKeyRef,
        onSessionHistorySyncMarkChange,
        lastAppliedSettlementGenerationRef,
        justFinishedAwaitingReconciliationRef,
        pendingRemotePresentation,
        createSyncMark: sessionSyncMark,
      },
      applyContext,
      appliedAck,
    );
    return "applied";
  }

  // A settled graph/selection/generation equivalence does not change branch, scroll, or indicator,
  // so it may bypass the position gate even when no cross-tab title hint survived. It must still
  // pass the unsafe-state gate before it can reopen revision/mutation state.
  if (
    !hasRetainedPartial &&
    applySafeEquivalentHistory(
      presentationGateEnabled,
      isFollowingRef,
      pendingRemotePresentation,
      titleOnlyParams,
      historyData,
      nextIdentity,
      isLoading,
      boundaryKey,
      dirtySaveBoundaryKeyRef,
      hasMessageEditDraftRef,
      justFinishedAwaitingReconciliationRef,
      visibleMessages,
      finishTitleOnlyEquivalence,
      applyContext,
      appliedAck,
    )
  ) {
    return "applied";
  }

  const remotePresentationGateOutcome = applyRemotePresentationGate(
    nextIdentity,
    presentationGateEnabled,
    params,
    syncProvenance,
    retainedPartialFallback,
  );
  if (remotePresentationGateOutcome !== null) {
    return remotePresentationGateOutcome;
  }

  if (!hasRetainedPartial && tryApplyTitleOnlyEquivalence(titleOnlyParams, nextIdentity, applyContext, appliedAck)) {
    finishTitleOnlyEquivalence();
    return "applied";
  }

  applyGraphHistoryLoad(
    sessionId,
    historyData,
    nextIdentity,
    {
      loadChatHistory,
      pendingActiveMessageIdAfterDeleteRef,
      preservedActiveMessageIdRef,
      crossTabSessionChangeHints,
      lastSyncedSessionKeyRef,
      lastAppliedSettlementGenerationRef,
    },
    applyContext,
    appliedAck,
  );
  commitSessionHistorySyncMark(
    lastSyncedSessionKeyRef,
    sessionSyncMark(sessionId, nextIdentity, syncProvenance),
    onSessionHistorySyncMarkChange,
  );
  // Settled runtime history actually reached the visible tree (whether via terminal
  // reconciliation, first load, own-active-id-intent bypass, or a safe immediate gate outcome):
  // the just-finished window this sync was protecting against is now closed.
  if (justFinishedAwaitingReconciliationRef) {
    justFinishedAwaitingReconciliationRef.current = false;
  }
  pendingRemotePresentation?.clearIfConverged(nextIdentity);
  return "applied";
};

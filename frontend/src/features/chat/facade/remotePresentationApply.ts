import { commitExactAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
import type { RuntimeHistoryApplyContext } from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import { createAppliedAck } from "@/features/chat/sessions/runtimeReconciliationFacade.ack";
import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import {
  type ChatBoundaryKey,
  type MessageId,
  type SessionId,
  type SessionRevision,
  type SettlementGeneration,
  trustedReconciliationEpisodeGeneration,
} from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "../sessions/chatHistoryQueryTypes";
import type { PendingRemotePresentationSnapshot } from "./pendingRemotePresentationState";
import {
  type AcceptedRemotePresentationIdentity,
  compareAcceptedRemotePresentationIdentity,
  createRemotePresentationIdentity,
  isRemotePresentationPendingProvenance,
  REMOTE_PRESENTATION_PROVENANCE,
  type RemotePresentationIdentityCandidate,
  type RemotePresentationUnsafeReasonKind,
} from "./remotePresentationContract";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import {
  commitSessionHistorySyncMark,
  type SessionHistorySyncMarkChangeHandler,
} from "./useChatPageEffects.sessionHistory.syncMark";
import {
  isSettledHistoryEquivalent,
  type TitleOnlyEquivalenceParams,
} from "./useChatPageEffects.sessionHistory.titleOnlyEquivalence";
import {
  type evaluateHistoryForPresentation,
  getUnsafeHistoryForPresentationReasonKind,
} from "./useChatPendingRemotePresentation";

export type PendingRemotePresentationApplyResult =
  | { readonly status: "applied" }
  | { readonly status: "title-only-applied" }
  | { readonly status: "stale" }
  | { readonly status: "unsafe"; readonly unsafeReasonKind: RemotePresentationUnsafeReasonKind }
  | { readonly status: "failed" };

export interface ApplyPendingRemotePresentationParams {
  pendingSnapshot: PendingRemotePresentationSnapshot;
  currentSessionId: SessionId | undefined;
  historyData: ChatHistoryResponse | undefined;
  activeMessageId: MessageId | null;
  visibleMessages: Message[];
  isFollowing: boolean;
  isStreaming: boolean;
  boundaryKey: ChatBoundaryKey;
  dirtySaveBoundaryKeyRef: React.RefObject<ChatBoundaryKey | null>;
  hasMessageEditDraftRef: React.RefObject<boolean>;
  justFinishedAwaitingReconciliationRef: React.RefObject<boolean>;
  lastAppliedSettlementGenerationRef: React.RefObject<SettlementGeneration | null>;
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>;
  onSessionHistorySyncMarkChange?: SessionHistorySyncMarkChangeHandler;
  crossTabSessionChangeHintsRef: React.RefObject<Map<SessionId, ChatSessionChangedMutation>>;
  loadChatHistory: (messages: ChatMessageResponse[], activeId?: MessageId | null) => void;
  clearIfConverged: (appliedIdentity: AcceptedRemotePresentationIdentity) => void;
}

const pendingIdentity = (pendingSnapshot: PendingRemotePresentationSnapshot): AcceptedRemotePresentationIdentity => ({
  ...pendingSnapshot.identity,
});

const hasMatchingPendingIdentity = (
  pendingSnapshot: PendingRemotePresentationSnapshot,
  currentSessionId: SessionId | undefined,
  historyData: ChatHistoryResponse | undefined,
): historyData is ChatHistoryResponse => {
  if (currentSessionId !== pendingSnapshot.sessionId || historyData?.session.id !== pendingSnapshot.sessionId) {
    return false;
  }
  const candidate: RemotePresentationIdentityCandidate = createRemotePresentationIdentity(historyData.runtime_history);
  return compareAcceptedRemotePresentationIdentity(candidate, pendingIdentity(pendingSnapshot)) === "accepted";
};

const createPresentationGateInput = (
  params: ApplyPendingRemotePresentationParams,
): Parameters<typeof evaluateHistoryForPresentation>[0] | null => {
  const { pendingSnapshot, currentSessionId, historyData } = params;
  if (!historyData || currentSessionId === undefined) {
    return null;
  }
  return {
    sessionId: currentSessionId,
    historyData,
    identity: pendingSnapshot.identity,
    activeMessageId: params.activeMessageId,
    isFollowing: params.isFollowing,
    isStreaming: params.isStreaming,
    boundaryKey: params.boundaryKey,
    dirtySaveBoundaryKeyRef: params.dirtySaveBoundaryKeyRef,
    hasMessageEditDraft: params.hasMessageEditDraftRef.current,
    justFinishedAwaitingReconciliation: params.justFinishedAwaitingReconciliationRef.current,
    provenance: pendingSnapshot.provenance,
    visibleMessages: params.visibleMessages,
  };
};

const commitAcceptedPresentation = (params: ApplyPendingRemotePresentationParams, revision: SessionRevision): void => {
  // The pending `Apply` click path is not fed by a live facade episode, so it proves its own
  // acceptance context here: `hasMatchingPendingIdentity` (checked by the caller before this
  // function runs) is this path's proof that `pendingSnapshot.identity` still matches the latest
  // settled query, which is what the exact-acceptance port requires before it will commit.
  const applyContext: RuntimeHistoryApplyContext = {
    reconciliationTriggerReason: "event",
    settledIdentity: params.pendingSnapshot.identity,
    episodeGeneration: trustedReconciliationEpisodeGeneration(0),
  };
  commitExactAcceptedApplyRevision(createAppliedAck(applyContext), applyContext, {
    ...params.pendingSnapshot.identity,
    revision,
  });
  commitSessionHistorySyncMark(
    params.lastSyncedSessionKeyRef,
    {
      kind: "session",
      sessionId: params.pendingSnapshot.sessionId,
      identity: params.pendingSnapshot.identity,
      provenance: REMOTE_PRESENTATION_PROVENANCE["accepted-apply"],
    },
    params.onSessionHistorySyncMarkChange,
  );
  params.justFinishedAwaitingReconciliationRef.current = false;
  params.lastAppliedSettlementGenerationRef.current = params.pendingSnapshot.identity.settlementGeneration;
  params.crossTabSessionChangeHintsRef.current.delete(params.pendingSnapshot.sessionId);
  params.clearIfConverged(params.pendingSnapshot.identity);
};

/**
 * Applies the pending snapshot currently shown by the indicator. The identity check is performed
 * against the latest settled query before any visible-state or revision mutation. Local unsafe
 * state is checked again at click time; only an explicit successful apply may reopen the gate.
 */
export const applyPendingRemotePresentation = (
  params: ApplyPendingRemotePresentationParams,
): PendingRemotePresentationApplyResult => {
  const { pendingSnapshot, historyData } = params;
  if (!isRemotePresentationPendingProvenance(pendingSnapshot.provenance)) {
    return { status: "failed" };
  }
  if (!hasMatchingPendingIdentity(pendingSnapshot, params.currentSessionId, historyData)) {
    return { status: "stale" };
  }

  const gateInput = createPresentationGateInput(params);
  if (!gateInput) {
    return { status: "stale" };
  }
  const unsafeReasonKind = getUnsafeHistoryForPresentationReasonKind(gateInput);
  if (unsafeReasonKind !== undefined) {
    return {
      status: "unsafe",
      unsafeReasonKind,
    };
  }

  const titleOnlyParams: TitleOnlyEquivalenceParams = {
    sessionId: pendingSnapshot.sessionId,
    historyData,
    crossTabSessionChangeHints: undefined,
    pendingActiveMessageIdAfterDeleteRef: { current: undefined },
    visibleMessages: params.visibleMessages,
    activeMessageId: params.activeMessageId,
    previousSettlementGeneration: params.lastAppliedSettlementGenerationRef.current,
  };
  if (isSettledHistoryEquivalent(titleOnlyParams)) {
    commitAcceptedPresentation(params, pendingSnapshot.identity.revision);
    return { status: "title-only-applied" };
  }

  try {
    const selection = historyData.runtime_history.selection;
    params.loadChatHistory(
      historyData.runtime_history.messages,
      selection.kind === "empty" ? null : selection.message_id,
    );
  } catch {
    return { status: "failed" };
  }

  commitAcceptedPresentation(params, pendingSnapshot.identity.revision);
  return { status: "applied" };
};

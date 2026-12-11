import { commitExactAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
import type { ReconciliationAppliedAck } from "@/features/chat/sessions/runtimeReconciliationFacade.ack";
import type { Message } from "@/types/chat";
import type { ChatBoundaryKey, MessageId, SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import { consumeLocalCanonicalHistorySync, hasLocalCanonicalHistorySync } from "../sessions/localCanonicalHistorySync";
import type { RuntimeHistoryApplyContext } from "../sessions/runtimeHistoryApplyOwner";
import type { RemotePresentationIdentity } from "./remotePresentationContract";
import { REMOTE_PRESENTATION_PROVENANCE, type RemotePresentationProvenance } from "./remotePresentationContract";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import {
  commitSessionHistorySyncMark,
  type SessionHistorySyncMarkChangeHandler,
} from "./useChatPageEffects.sessionHistory.syncMark";
import type { ChatPendingRemotePresentationState } from "./useChatPendingRemotePresentation";
import { hasUnsafeHistoryForPresentation } from "./useChatPendingRemotePresentation";

interface LocalCanonicalHistorySyncCheckParams {
  readonly sessionId: SessionId;
  readonly historyData: SettledSessionHistoryView;
  readonly isLoading: boolean;
  readonly boundaryKey: ChatBoundaryKey;
  readonly activeMessageId: MessageId | null;
  readonly isFollowing: boolean;
  readonly visibleMessages: readonly Message[] | undefined;
  readonly dirtySaveBoundaryKeyRef: React.RefObject<ChatBoundaryKey | null> | undefined;
  readonly hasMessageEditDraft: boolean;
  readonly justFinishedAwaitingReconciliation: boolean;
}

export const consumeSafeLocalCanonicalHistorySync = (
  nextIdentity: RemotePresentationIdentity,
  params: LocalCanonicalHistorySyncCheckParams,
  presentationGateEnabled: boolean,
): boolean => {
  const identity = {
    revision: nextIdentity.revision,
    settlementGeneration: nextIdentity.settlementGeneration,
  };
  if (!presentationGateEnabled || !hasLocalCanonicalHistorySync(params.sessionId, identity)) {
    return false;
  }
  if (
    hasUnsafeHistoryForPresentation({
      sessionId: params.sessionId,
      historyData: params.historyData,
      identity: nextIdentity,
      activeMessageId: params.activeMessageId,
      isFollowing: params.isFollowing,
      isStreaming: params.isLoading,
      boundaryKey: params.boundaryKey,
      dirtySaveBoundaryKeyRef: params.dirtySaveBoundaryKeyRef ?? { current: null },
      hasMessageEditDraft: params.hasMessageEditDraft,
      justFinishedAwaitingReconciliation: params.justFinishedAwaitingReconciliation,
      provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
      visibleMessages: params.visibleMessages,
    })
  ) {
    return false;
  }
  return consumeLocalCanonicalHistorySync(params.sessionId, identity);
};

interface CommitLocalCanonicalHistoryPresentationParams {
  readonly lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>;
  readonly onSessionHistorySyncMarkChange?: SessionHistorySyncMarkChangeHandler;
  readonly lastAppliedSettlementGenerationRef: React.RefObject<SettlementGeneration | null> | undefined;
  readonly justFinishedAwaitingReconciliationRef: React.RefObject<boolean> | undefined;
  readonly pendingRemotePresentation: ChatPendingRemotePresentationState | undefined;
  readonly createSyncMark: (
    sessionId: SessionId,
    identity: RemotePresentationIdentity,
    provenance: RemotePresentationProvenance,
  ) => SessionHistorySyncMark;
}

export const commitLocalCanonicalHistoryPresentation = (
  sessionId: SessionId,
  identity: RemotePresentationIdentity,
  params: CommitLocalCanonicalHistoryPresentationParams,
  context: RuntimeHistoryApplyContext,
  ack: ReconciliationAppliedAck,
): void => {
  commitExactAcceptedApplyRevision(ack, context, identity);
  commitSessionHistorySyncMark(
    params.lastSyncedSessionKeyRef,
    params.createSyncMark(sessionId, identity, REMOTE_PRESENTATION_PROVENANCE["local-proven"]),
    params.onSessionHistorySyncMarkChange,
  );
  if (params.lastAppliedSettlementGenerationRef) {
    params.lastAppliedSettlementGenerationRef.current = identity.settlementGeneration;
  }
  if (params.justFinishedAwaitingReconciliationRef) {
    params.justFinishedAwaitingReconciliationRef.current = false;
  }
  params.pendingRemotePresentation?.clearIfConverged(identity);
};

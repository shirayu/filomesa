import {
  commitExactAcceptedApplyRevision,
  isSessionMutationGateClosed,
} from "@/features/chat/sessions/chatSaveCoordinator";
import {
  createAppliedAck,
  type ReconciliationAckResult,
} from "@/features/chat/sessions/runtimeReconciliationFacade.ack";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import type { RuntimeHistoryApplyContext } from "../sessions/runtimeHistoryApplyOwner";
import { areRemotePresentationIdentitiesEqual } from "./remotePresentationContract";
import {
  createSessionHistoryIdentity,
  isSameClockSelectionConflict,
  type SyncSessionHistoryStateParams,
  shouldSyncSessionHistory,
} from "./useChatPageEffects.sessionHistory";
import { applySettledHistory } from "./useChatPageEffects.sessionHistory.presentationGate";

/**
 * The apply-owner commit path only ever reads `historyData.session.id` and `historyData.runtime_history`
 * (never `export_info` or `workflow_execution_history`) through the `applySettledHistory` call graph,
 * so this minimal, structurally-typed wrapper around the raw settled payload is sufficient and does
 * not require the metadata/workflow responses `getRuntimeBackedChatHistory` fetches in parallel.
 */
const wrapSettledPayloadForApplyOwner = (
  sessionId: SessionId,
  payload: RuntimeHistorySettledResponse,
): SettledSessionHistoryView => ({
  session: { id: sessionId },
  runtime_history: payload,
});

/**
 * Params shared by the render-driven sync (`syncSessionHistoryState`) and the reconciliation
 * apply-owner commit path: everything `applySettledHistory` needs except the settled payload
 * itself, which the caller supplies per invocation.
 */
export type SessionHistoryApplyOwnerToken = symbol;

export type SessionHistoryApplyOwnerParams = Pick<
  SyncSessionHistoryStateParams,
  | "isLoading"
  | "loadChatHistory"
  | "pendingActiveMessageIdAfterDeleteRef"
  | "preservedActiveMessageIdRef"
  | "lastSyncedSessionKeyRef"
  | "onSessionHistorySyncMarkChange"
  | "crossTabSessionChangeHints"
  | "visibleMessages"
  | "activeMessageId"
  | "lastAppliedSettlementGenerationRef"
  | "isFollowingRef"
  | "justFinishedAwaitingReconciliationRef"
  | "pendingRemotePresentation"
  | "dirtySaveBoundaryKeyRef"
  | "hasMessageEditDraftRef"
> & {
  /** Identity of the render/session currently backing the mutable apply params ref. */
  sessionId: SessionId | undefined;
  /** Lifecycle identity captured by the registered owner callback. */
  ownerToken: SessionHistoryApplyOwnerToken;
};

/**
 * Runs the same gated commit as the render-driven sync, but synchronously (no
 * `requestAnimationFrame`/`startTransition` defer), for the reconciliation facade's apply owner:
 * the facade needs to know, before it acknowledges the episode, whether this exact settled identity
 * reached a real state-owner transition (committed to the visible tree, or handed off to pending
 * presentation for explicit apply), so a stale identity is never acknowledged as delivered.
 * `applySettledHistory`'s own return value is used directly instead of re-reading
 * `pendingRemotePresentation` state afterward, since `setPendingSnapshot` updates React state
 * asynchronously and would not yet reflect a snapshot set earlier in this same call.
 */
export const commitSettledHistoryForApplyOwner = (
  sessionId: SessionId,
  payload: RuntimeHistorySettledResponse,
  params: SessionHistoryApplyOwnerParams,
  context: RuntimeHistoryApplyContext,
): ReconciliationAckResult => {
  const { settledIdentity, episodeGeneration } = context;
  const reject = (rejectionReason: "stale" | "contract-conflict"): ReconciliationAckResult => ({
    accepted: false,
    rejectionReason,
    settledIdentity,
    episodeGeneration,
  });

  if (params.sessionId !== sessionId) {
    return reject("stale");
  }

  const {
    isLoading,
    loadChatHistory,
    pendingActiveMessageIdAfterDeleteRef,
    preservedActiveMessageIdRef,
    lastSyncedSessionKeyRef,
    onSessionHistorySyncMarkChange,
    crossTabSessionChangeHints,
    visibleMessages,
    activeMessageId = null,
    lastAppliedSettlementGenerationRef,
    isFollowingRef,
    justFinishedAwaitingReconciliationRef,
    pendingRemotePresentation,
    dirtySaveBoundaryKeyRef,
    hasMessageEditDraftRef,
  } = params;

  const historyData = wrapSettledPayloadForApplyOwner(sessionId, payload);
  const nextIdentity = createSessionHistoryIdentity(sessionId, historyData);
  if (nextIdentity === null) {
    return reject("stale");
  }
  if (!areRemotePresentationIdentitiesEqual(nextIdentity, settledIdentity)) {
    return reject("stale");
  }

  // A same-clock-selection-conflict can never be a legitimate transport race (it disagrees with
  // the identity this tab already committed at the exact same revision/generation), so it must
  // terminal-handoff as a contract failure before either the non-sync or the safe-apply path below
  // could otherwise treat it as a silent non-effect or an accepted transition.
  if (isSameClockSelectionConflict(sessionId, historyData, lastSyncedSessionKeyRef)) {
    return reject("contract-conflict");
  }

  const shouldSync = shouldSyncSessionHistory({
    sessionId,
    historyData,
    lastSyncedSessionKeyRef,
    pendingActiveMessageIdAfterDeleteRef,
  });
  if (!shouldSync) {
    const currentIdentity =
      lastSyncedSessionKeyRef.current?.kind === "session" ? lastSyncedSessionKeyRef.current.identity : null;
    if (
      isSessionMutationGateClosed(sessionId) &&
      currentIdentity !== null &&
      nextIdentity.session === currentIdentity.session &&
      nextIdentity.revision === currentIdentity.revision &&
      nextIdentity.settlementGeneration === currentIdentity.settlementGeneration
    ) {
      // A recovery can observe the already-rendered settled identity while the stream's durable
      // settlement is catching up. It is still canonical evidence for this closed gate; treating
      // it as an accepted no-op without reopening would leave the session permanently blocked.
      commitExactAcceptedApplyRevision(createAppliedAck(context), context, nextIdentity);
    }
    // Already reflected in the current sync mark (a prior call already reached a real
    // transition for this or a newer identity): a non-effect here is not a rejection. It is still
    // an exact "applied" ack for the identity this attempt settled, not a transport-completion guess.
    return { accepted: true, disposition: "applied", settledIdentity, episodeGeneration };
  }

  const boundaryKey = createChatBoundaryKeyForSessionState({ isTempMode: false, currentSessionId: sessionId });
  const isLocalStreamRecovery = context.reconciliationTriggerReason === "local-stream";
  const outcome = applySettledHistory(
    nextIdentity,
    {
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
      justFinishedAwaitingReconciliationRef: isLocalStreamRecovery
        ? { current: false }
        : justFinishedAwaitingReconciliationRef,
      pendingRemotePresentation,
      dirtySaveBoundaryKeyRef,
      hasMessageEditDraftRef,
    },
    context,
  );
  if (isLocalStreamRecovery && outcome === "applied" && justFinishedAwaitingReconciliationRef) {
    justFinishedAwaitingReconciliationRef.current = false;
  }
  if (outcome === "applied") {
    return { accepted: true, disposition: "applied", settledIdentity, episodeGeneration };
  }
  if (outcome === "pending") {
    return {
      accepted: true,
      disposition: "pending",
      settledIdentity,
      pendingSnapshotIdentity: nextIdentity,
      episodeGeneration,
    };
  }
  return reject("stale");
};

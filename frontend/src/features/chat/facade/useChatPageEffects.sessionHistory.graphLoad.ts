import { clearLocalActionOnAcceptedSettlement } from "@/features/chat/sessions/chatLocalActionLedger";
import { commitExactAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
import type { RuntimeHistoryApplyContext } from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import type { ReconciliationAppliedAck } from "@/features/chat/sessions/runtimeReconciliationFacade.ack";
import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import { PRESENTATION_ORIGIN_KIND } from "@/types/api/contracts.gen";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { MessageId, SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import { classifyPresentationOrigin } from "./presentationOriginContract";
import type { RemotePresentationIdentity } from "./remotePresentationContract";
import { loadHistoryWithPreferredActiveId } from "./useChatPageEffects.helpers";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";

/**
 * A settled snapshot's canonical selection is only used to bypass local active-id preservation
 * when this tab's own local ledger proves it caused this settlement (`local-proven`). This
 * replaces the previous `runtime_reconciliation_reason`-based trigger matching (`mutation-
 * completion`/`stop-complete`), which conflated fetch trigger with data causality and could be
 * defeated by an unrelated same-tab trigger (visible/event/route) racing the same completion.
 */
export const getTerminalSelectedLeaf = (historyData: SettledSessionHistoryView): MessageId | null => {
  const origin = classifyPresentationOrigin({
    sessionId: historyData.session.id,
    actionSettlement: historyData.runtime_history.action_settlement,
  });
  if (origin !== PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN) {
    return null;
  }
  const selection = historyData.runtime_history.selection;
  if (selection?.kind !== "selected-leaf") {
    return null;
  }
  return selection.message_id;
};

interface ApplyGraphHistoryLoadParams {
  loadChatHistory: (messages: ChatMessageResponse[], activeId?: MessageId | null) => void;
  pendingActiveMessageIdAfterDeleteRef: React.RefObject<MessageId | null | undefined>;
  preservedActiveMessageIdRef: React.RefObject<MessageId | null | undefined>;
  crossTabSessionChangeHints?: React.RefObject<Map<SessionId, ChatSessionChangedMutation>>;
  lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null>;
  lastAppliedSettlementGenerationRef?: React.RefObject<SettlementGeneration | null>;
}

/**
 * Loads the settled runtime history into visible state and, as the accepted apply, commits the
 * revision and records the settlement generation. A cross-tab hint is only
 * actionable once the fetched data actually differs from what this tab last
 * applied (the full identity changed). shouldSync can also be true purely because of an unrelated same-tab
 * trigger (a pending delete) while historyData is still the pre-convergence snapshot, or because
 * that same-tab delete's own refetch happens to land new data in the same pass;
 * loadHistoryWithPreferredActiveId gives pending-delete priority over canonical
 * selection in both cases, so the hint is not acted on. Consuming the hint
 * based on an input rather than the branch actually taken would discard it
 * before the refetch that carries the other tab's canonical change arrives.
 * Only the canonical-selection branch consumes the hint.
 */
export const applyGraphHistoryLoad = (
  sessionId: SessionId,
  historyData: SettledSessionHistoryView,
  nextIdentity: RemotePresentationIdentity,
  params: ApplyGraphHistoryLoadParams,
  context: RuntimeHistoryApplyContext,
  ack: ReconciliationAppliedAck,
): void => {
  const { crossTabSessionChangeHints, loadChatHistory, lastAppliedSettlementGenerationRef } = params;
  // Classify and read the terminal-selection bypass before clearing the ledger below: clearing
  // first would make the very settlement that proves local causation look unproven to this same
  // classification call.
  const terminalActiveMessageId = getTerminalSelectedLeaf(historyData);
  const actionSettlement = historyData.runtime_history.action_settlement;
  const selection = historyData.runtime_history.selection;
  const selectionResult = loadHistoryWithPreferredActiveId(
    historyData.runtime_history.messages,
    loadChatHistory,
    params.pendingActiveMessageIdAfterDeleteRef,
    params.preservedActiveMessageIdRef,
    {
      canonicalActiveMessageId: selection.kind === "empty" ? null : selection.message_id,
      terminalActiveMessageId,
    },
  );
  if (selectionResult === "canonical-selection" && terminalActiveMessageId === null) {
    crossTabSessionChangeHints?.current.delete(sessionId);
  }
  commitExactAcceptedApplyRevision(ack, context, nextIdentity);
  if (lastAppliedSettlementGenerationRef) {
    lastAppliedSettlementGenerationRef.current = nextIdentity.settlementGeneration;
  }
  // Clear only after the history snapshot has been accepted into the visible tree. The ledger
  // remains the proof source while classification and selection are computed above.
  if (
    actionSettlement != null &&
    classifyPresentationOrigin({ sessionId, actionSettlement }) === PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN
  ) {
    clearLocalActionOnAcceptedSettlement(sessionId, actionSettlement.action_id);
  }
};

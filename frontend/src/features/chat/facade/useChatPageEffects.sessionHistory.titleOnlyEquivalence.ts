import { commitExactAcceptedApplyRevision } from "@/features/chat/sessions/chatSaveCoordinator";
import type { ReconciliationAppliedAck } from "@/features/chat/sessions/runtimeReconciliationFacade.ack";
import { isGraphMutation } from "@/features/chat/sessions/useChatCrossTabSessionSync";
import type { ChatSessionChangedMutation } from "@/services/crossTabEvents";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { MessageId, SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import type { SettledSessionHistoryView } from "../sessions/chatHistoryQueryTypes";
import type { RuntimeHistoryApplyContext } from "../sessions/runtimeHistoryApplyOwner";
import type { RemotePresentationIdentity } from "./remotePresentationContract";

/**
 * Lightweight graph-identity check for the title-only equivalence shortcut: true
 * only if the settled runtime history carries exactly the same message id set and parent edges as
 * what is currently visible. This intentionally ignores text/part content (a title-updated hint
 * cannot change it) and is not a general tree-diff; a mismatch of any kind routes to the normal
 * graph safety/pending path instead of asserting a specific difference.
 */
const isGraphIdentityEqual = (visibleMessages: Message[], settledMessages: ChatMessageResponse[]): boolean => {
  if (visibleMessages.length !== settledMessages.length) {
    return false;
  }
  const visibleParentById = new Map(visibleMessages.map((message) => [message.id, message.parent_chat_message_id]));
  for (const settled of settledMessages) {
    if (!visibleParentById.has(settled.id)) {
      return false;
    }
    if (visibleParentById.get(settled.id) !== settled.parent_chat_message_id) {
      return false;
    }
  }
  return true;
};

/**
 * Selection-identity check: the settled runtime history's selected leaf
 * must match this tab's visible active message id. A title-updated hint cannot itself move the
 * active leaf, so any divergence here means the settled snapshot disagrees with what this tab
 * shows and must not be asserted equivalent by graph identity alone.
 */
const isSelectionIdentityEqual = (
  activeMessageId: MessageId | null,
  runtimeSelection: SettledSessionHistoryView["runtime_history"]["selection"],
): boolean => {
  if (runtimeSelection === undefined) {
    return false;
  }
  if (runtimeSelection.kind === "empty") {
    return activeMessageId === null;
  }
  return runtimeSelection.message_id === activeMessageId;
};

/**
 * Settlement-generation equivalence check: title-only equivalence requires
 * the settled snapshot's generation to be present and exactly equal to the last generation this
 * tab actually applied. Monotonic ordering is a separate concern; a newer value is not identity
 * evidence for the visible tree.
 */
const isSettlementGenerationEquivalent = (
  previousSettlementGeneration: SettlementGeneration | null | undefined,
  settledSettlementGeneration: SettlementGeneration | undefined,
): boolean => {
  if (previousSettlementGeneration === null || previousSettlementGeneration === undefined) {
    return false;
  }
  if (settledSettlementGeneration === undefined) {
    return false;
  }
  return settledSettlementGeneration === previousSettlementGeneration;
};

export interface TitleOnlyEquivalenceParams {
  sessionId: SessionId;
  historyData: SettledSessionHistoryView;
  crossTabSessionChangeHints: React.RefObject<Map<SessionId, ChatSessionChangedMutation>> | undefined;
  pendingActiveMessageIdAfterDeleteRef: React.RefObject<MessageId | null | undefined>;
  visibleMessages: Message[] | undefined;
  activeMessageId: MessageId | null;
  previousSettlementGeneration: SettlementGeneration | null | undefined;
}

/**
 * Checks the validated settled-history identity without requiring a cross-tab hint. Explicit
 * apply owns this path: graph, selection, and settlement generation must already be equivalent,
 * so only the accepted revision handoff is allowed to change.
 */
export const isSettledHistoryEquivalent = ({
  historyData,
  visibleMessages,
  activeMessageId,
  previousSettlementGeneration,
}: TitleOnlyEquivalenceParams): boolean =>
  visibleMessages !== undefined &&
  isGraphIdentityEqual(visibleMessages, historyData.runtime_history.messages) &&
  isSelectionIdentityEqual(activeMessageId, historyData.runtime_history.selection) &&
  isSettlementGenerationEquivalent(previousSettlementGeneration, historyData.runtime_history.settlement_generation);

/**
 * Pure title-only equivalence check: a title-updated hint whose settled runtime
 * history is graph/selection/settlement-generation identity-equal to what is currently visible
 * may commit the revision and reopen the persisted mutation gate without touching
 * branch/scroll/indicator. This check has no side effects so the presentation caller can enforce
 * its unsafe-state precedence before committing the shortcut.
 */
const isTitleOnlyEquivalence = (params: TitleOnlyEquivalenceParams): boolean => {
  const { sessionId, crossTabSessionChangeHints, pendingActiveMessageIdAfterDeleteRef } = params;
  const changedMutation = crossTabSessionChangeHints?.current.get(sessionId);
  const isTitleOnlyHint = changedMutation !== undefined && !isGraphMutation(changedMutation);
  return (
    isTitleOnlyHint && pendingActiveMessageIdAfterDeleteRef.current === undefined && isSettledHistoryEquivalent(params)
  );
};

/** Commits a previously verified title-only equivalence without changing visible chat state. */
export const commitTitleOnlyEquivalence = (
  { sessionId, crossTabSessionChangeHints }: TitleOnlyEquivalenceParams,
  nextIdentity: RemotePresentationIdentity,
  context: RuntimeHistoryApplyContext,
  ack: ReconciliationAppliedAck,
): void => {
  crossTabSessionChangeHints?.current.delete(sessionId);
  commitExactAcceptedApplyRevision(ack, context, nextIdentity);
};

/**
 * Title-only equivalence shortcut for callers that do not have another safety gate to enforce.
 * Presentation callers should run `isTitleOnlyEquivalence` first, check their unsafe conditions,
 * then call `commitTitleOnlyEquivalence`.
 */
export const tryApplyTitleOnlyEquivalence = (
  params: TitleOnlyEquivalenceParams,
  nextIdentity: RemotePresentationIdentity,
  context: RuntimeHistoryApplyContext,
  ack: ReconciliationAppliedAck,
): boolean => {
  if (!isTitleOnlyEquivalence(params)) {
    return false;
  }
  commitTitleOnlyEquivalence(params, nextIdentity, context, ack);
  return true;
};

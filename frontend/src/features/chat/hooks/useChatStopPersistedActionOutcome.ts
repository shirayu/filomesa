import type { PersistedActionStep } from "@/features/chat/persistence/evidence";
import { DURABLE_ACTION_KIND, type DurableActionKind, PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import type { RuntimeHistorySettledResponse, TerminalActionSettlement } from "@/types/api/types.gen";
import {
  createNonNotifyingNoopResult,
  createPersistedActionSavedResult,
  PERSISTED_ACTION_KIND,
  type PersistedActionKind,
  type PersistedMessageActionResult,
} from "./useChatPersistedActionOutcome";

const stopPartialActionKindForDurableAction = (actionKind: DurableActionKind): PersistedActionKind =>
  actionKind === DURABLE_ACTION_KIND.CONTINUE
    ? PERSISTED_ACTION_KIND.STOP_PARTIAL_CONTINUATION
    : PERSISTED_ACTION_KIND.STOP_PARTIAL_ASSISTANT;

const stopPartialStepForAction = (actionKind: PersistedActionKind): PersistedActionStep =>
  actionKind === PERSISTED_ACTION_KIND.STOP_PARTIAL_CONTINUATION
    ? PERSISTED_MUTATION_STEP_KIND.ABORT_CONTINUATION_PARTIAL_PERSIST
    : PERSISTED_MUTATION_STEP_KIND.ABORT_SEND_PARTIAL_PERSIST;

export const stopSettlementToPersistedActionResult = (
  settlement: TerminalActionSettlement,
): PersistedMessageActionResult =>
  stopPartialSettlementToPersistedActionResult({
    evidenceKind: "stop-settlement",
    actionKind: settlement.action_kind,
    sessionId: settlement.session_id,
    revision: settlement.revision,
    selectedMessageId: settlement.selected_message_id,
    terminalResult: settlement.terminal_result,
  });

export const runtimeHistorySettlementToPersistedActionResult = (
  history: RuntimeHistorySettledResponse,
): PersistedMessageActionResult => {
  if (!history.action_settlement) {
    return createNonNotifyingNoopResult();
  }
  return stopPartialSettlementToPersistedActionResult({
    evidenceKind: "runtime-history-settlement",
    actionKind: history.action_settlement.action_kind,
    sessionId: history.session_id,
    revision: history.action_settlement.revision,
    selectedMessageId: history.action_settlement.selected_message_id,
    terminalResult: history.action_settlement.terminal_result,
  });
};

const stopPartialSettlementToPersistedActionResult = ({
  evidenceKind,
  actionKind: durableActionKind,
  sessionId,
  revision,
  selectedMessageId,
  terminalResult,
}: {
  evidenceKind: "stop-settlement" | "runtime-history-settlement";
  actionKind: DurableActionKind;
  sessionId: TerminalActionSettlement["session_id"];
  revision: TerminalActionSettlement["revision"];
  selectedMessageId: TerminalActionSettlement["selected_message_id"];
  terminalResult: TerminalActionSettlement["terminal_result"];
}): PersistedMessageActionResult => {
  if (terminalResult.partial !== true) {
    return createNonNotifyingNoopResult();
  }
  const actionKind = stopPartialActionKindForDurableAction(durableActionKind);
  const step = stopPartialStepForAction(actionKind);
  if (!selectedMessageId) {
    return { status: "failed", failedStep: step };
  }
  return createPersistedActionSavedResult({
    actionKind,
    evidenceByStep: {
      [step]: {
        kind: evidenceKind,
        sessionId,
        revision,
        step,
        messageId: selectedMessageId,
      },
    },
    expectedMessageIdByStep: { [step]: selectedMessageId },
  });
};

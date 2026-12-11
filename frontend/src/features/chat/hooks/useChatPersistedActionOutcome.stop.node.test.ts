import { describe, expect, it } from "vitest";
import {
  buildActionId,
  buildMessageId,
  buildSessionId,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { PERSISTED_MUTATION_STEP_KIND } from "@/types/api/contracts.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { classifyPersistedActionSaveStatus } from "../facade/persistedActionSaveStatus";
import {
  runtimeHistorySettlementToPersistedActionResult,
  stopSettlementToPersistedActionResult,
} from "./useChatStopPersistedActionOutcome";

describe("stopSettlementToPersistedActionResult", () => {
  it("turns complete stop settlement proof for a partial send into a saved outcome", () => {
    "stop-partial-terminal-saved-visible";
    const result = stopSettlementToPersistedActionResult({
      status: "terminal-complete",
      action_id: buildActionId("action-1"),
      action_kind: "send",
      session_id: buildSessionId("session-1"),
      revision: trustedSessionRevision(3),
      settlement_generation: buildSettlementGeneration(1),
      selection_kind: "selected-leaf",
      selected_message_id: buildMessageId("assistant-partial"),
      terminal_result: { status: "persisted", partial: true },
    });

    expect(result).toMatchObject({
      status: "saved",
      actionKind: "stop-partial-assistant",
      evidenceByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ABORT_SEND_PARTIAL_PERSIST]: {
          kind: "stop-settlement",
          messageId: buildMessageId("assistant-partial"),
        },
      },
    });
    expect(
      classifyPersistedActionSaveStatus({
        outcome: result,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("saved");
  });

  it("does not treat a complete stop response without partial proof as saved", () => {
    const result = stopSettlementToPersistedActionResult({
      status: "terminal-complete",
      action_id: buildActionId("action-1"),
      action_kind: "send",
      session_id: buildSessionId("session-1"),
      revision: trustedSessionRevision(3),
      settlement_generation: buildSettlementGeneration(1),
      selection_kind: "selected-leaf",
      selected_message_id: buildMessageId("user-fallback"),
      terminal_result: { status: "stopped", partial: false },
    });

    expect(result).toEqual({ status: "noop", notify: false });
  });
});

describe("runtimeHistorySettlementToPersistedActionResult", () => {
  it("turns runtime-history stop partial proof into a saved outcome", () => {
    const result = runtimeHistorySettlementToPersistedActionResult({
      status: "settled",
      session_id: buildSessionId("session-1"),
      revision: trustedSessionRevision(3),
      settlement_generation: buildSettlementGeneration(1),
      selection: { kind: "selected-leaf", message_id: buildMessageId("assistant-partial") },
      messages: [],
      workflow_history: [],
      action_settlement: {
        action_id: buildActionId("action-1"),
        action_kind: "send",
        revision: trustedSessionRevision(3),
        settlement_generation: buildSettlementGeneration(1),
        selected_message_id: buildMessageId("assistant-partial"),
        terminal_result: { status: "persisted", partial: true },
      },
    });

    expect(result).toMatchObject({
      status: "saved",
      actionKind: "stop-partial-assistant",
      evidenceByStep: {
        [PERSISTED_MUTATION_STEP_KIND.ABORT_SEND_PARTIAL_PERSIST]: {
          kind: "runtime-history-settlement",
          messageId: buildMessageId("assistant-partial"),
        },
      },
    });
    expect(
      classifyPersistedActionSaveStatus({
        outcome: result,
        isTempMode: false,
        currentSessionId: buildSessionId("session-1"),
      }),
    ).toBe("saved");
  });

  it("does not treat settled runtime history without action proof as saved", () => {
    const result = runtimeHistorySettlementToPersistedActionResult({
      status: "settled",
      session_id: buildSessionId("session-1"),
      revision: trustedSessionRevision(3),
      settlement_generation: buildSettlementGeneration(1),
      selection: { kind: "selected-leaf", message_id: buildMessageId("assistant-partial") },
      messages: [],
      workflow_history: [],
      action_settlement: null,
    });

    expect(result).toEqual({ status: "noop", notify: false });
  });
});

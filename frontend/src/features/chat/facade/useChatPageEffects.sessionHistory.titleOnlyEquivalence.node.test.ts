import { describe, expect, it } from "vitest";
import { resetChatSaveCoordinatorForTest } from "@/features/chat/sessions/chatSaveCoordinator";
import type { RuntimeHistoryApplyContext } from "@/features/chat/sessions/runtimeHistoryApplyOwner";
import { CHAT_SESSION_CHANGED_MUTATION } from "@/services/crossTabEvents";
import {
  buildMessageId,
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { SessionId } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "../sessions/chatHistoryQueryTypes";
import { createAppliedAck } from "../sessions/runtimeReconciliationFacade.ack";
import { createRemotePresentationIdentity } from "./remotePresentationContract";
import { tryApplyTitleOnlyEquivalence } from "./useChatPageEffects.sessionHistory.titleOnlyEquivalence";
import { buildChatHistoryResponse, buildMessage, buildSessionResponse } from "./useChatPageEffects.testUtils";

const sessionId: SessionId = buildSessionId("session-1");

const titleOnlyHints = () => {
  const map = new Map();
  map.set(sessionId, CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED);
  return { current: map };
};

const identityAndContextFor = (historyData: ChatHistoryResponse) => {
  const identity = createRemotePresentationIdentity(historyData.runtime_history);
  const context: RuntimeHistoryApplyContext = {
    reconciliationTriggerReason: "route",
    settledIdentity: identity,
    episodeGeneration: buildReconciliationEpisodeGeneration(1),
  };
  return { identity, context };
};

describe("tryApplyTitleOnlyEquivalence - selection/settlement-generation equality", () => {
  const visibleMessages = [
    buildMessage("root", null, "user", "root"),
    buildMessage("child1", "root", "assistant", "assistant"),
  ];
  const settledMessages = [
    buildMessage("root", null, "user", "root"),
    buildMessage("child1", "root", "assistant", "assistant"),
  ];

  it("commits the shortcut when graph, selection, and settlement generation are all equal", () => {
    resetChatSaveCoordinatorForTest();
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      settledMessages,
      {
        selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
        settlement_generation: buildSettlementGeneration(5),
      },
    );
    const { identity, context } = identityAndContextFor(historyData);
    const applied = tryApplyTitleOnlyEquivalence(
      {
        sessionId,
        historyData,
        crossTabSessionChangeHints: titleOnlyHints(),
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        visibleMessages,
        activeMessageId: buildMessageId("child1"),
        previousSettlementGeneration: buildSettlementGeneration(5),
      },
      identity,
      context,
      createAppliedAck(context),
    );
    expect(applied).toBe(true);
  });

  it("does not commit the shortcut when the settled selection differs from the visible active message id", () => {
    resetChatSaveCoordinatorForTest();
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      settledMessages,
      {
        // Settled selection points at "root", but this tab's visible active id is "child1": the
        // graph identity check alone (message id/parent sets) would miss this divergence.
        selection: { kind: "selected-leaf", message_id: buildMessageId("root") },
        settlement_generation: buildSettlementGeneration(5),
      },
    );
    const { identity, context } = identityAndContextFor(historyData);
    const applied = tryApplyTitleOnlyEquivalence(
      {
        sessionId,
        historyData,
        crossTabSessionChangeHints: titleOnlyHints(),
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        visibleMessages,
        activeMessageId: buildMessageId("child1"),
        previousSettlementGeneration: buildSettlementGeneration(4),
      },
      identity,
      context,
      createAppliedAck(context),
    );
    expect(applied).toBe(false);
  });

  it("does not commit the shortcut when settlement generation regresses relative to the last applied value", () => {
    resetChatSaveCoordinatorForTest();
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      settledMessages,
      {
        selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
        // Stale/out-of-order settlement generation: must not be treated as equivalent to the current
        // visible state even though the graph and selection happen to match.
        settlement_generation: buildSettlementGeneration(3),
      },
    );
    const { identity, context } = identityAndContextFor(historyData);
    const applied = tryApplyTitleOnlyEquivalence(
      {
        sessionId,
        historyData,
        crossTabSessionChangeHints: titleOnlyHints(),
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        visibleMessages,
        activeMessageId: buildMessageId("child1"),
        previousSettlementGeneration: buildSettlementGeneration(4),
      },
      identity,
      context,
      createAppliedAck(context),
    );
    expect(applied).toBe(false);
  });

  it("does not commit the shortcut when settlement generation is newer than the last applied value", () => {
    resetChatSaveCoordinatorForTest();
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      settledMessages,
      {
        selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
        settlement_generation: buildSettlementGeneration(5),
      },
    );
    const { identity, context } = identityAndContextFor(historyData);
    const applied = tryApplyTitleOnlyEquivalence(
      {
        sessionId,
        historyData,
        crossTabSessionChangeHints: titleOnlyHints(),
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        visibleMessages,
        activeMessageId: buildMessageId("child1"),
        previousSettlementGeneration: buildSettlementGeneration(4),
      },
      identity,
      context,
      createAppliedAck(context),
    );
    expect(applied).toBe(false);
  });

  it("does not commit the shortcut when the previous visible generation is unproven", () => {
    resetChatSaveCoordinatorForTest();
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      settledMessages,
      {
        selection: { kind: "selected-leaf", message_id: buildMessageId("child1") },
        settlement_generation: buildSettlementGeneration(5),
      },
    );
    const { identity, context } = identityAndContextFor(historyData);
    const applied = tryApplyTitleOnlyEquivalence(
      {
        sessionId,
        historyData,
        crossTabSessionChangeHints: titleOnlyHints(),
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        visibleMessages,
        activeMessageId: buildMessageId("child1"),
        previousSettlementGeneration: undefined,
      },
      identity,
      context,
      createAppliedAck(context),
    );
    expect(applied).toBe(false);
  });

  it("does not commit the shortcut when settlement generation is missing from the settled snapshot", () => {
    resetChatSaveCoordinatorForTest();
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      settledMessages,
      { selection: { kind: "selected-leaf", message_id: buildMessageId("child1") } },
    );
    Reflect.deleteProperty(historyData.runtime_history, "settlement_generation");
    const { identity, context } = identityAndContextFor(historyData);
    const applied = tryApplyTitleOnlyEquivalence(
      {
        sessionId,
        historyData,
        crossTabSessionChangeHints: titleOnlyHints(),
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        visibleMessages,
        activeMessageId: buildMessageId("child1"),
        previousSettlementGeneration: buildSettlementGeneration(4),
      },
      identity,
      context,
      createAppliedAck(context),
    );
    expect(applied).toBe(false);
  });

  it("still routes graph differences to the normal safety/pending path regardless of selection/settlement equality", () => {
    resetChatSaveCoordinatorForTest();
    const differentGraphMessages = [buildMessage("root", null, "user", "root")];
    const historyData = buildChatHistoryResponse(
      buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
      differentGraphMessages,
      {
        selection: { kind: "selected-leaf", message_id: buildMessageId("root") },
        settlement_generation: buildSettlementGeneration(5),
      },
    );
    const { identity, context } = identityAndContextFor(historyData);
    const applied = tryApplyTitleOnlyEquivalence(
      {
        sessionId,
        historyData,
        crossTabSessionChangeHints: titleOnlyHints(),
        pendingActiveMessageIdAfterDeleteRef: { current: undefined },
        visibleMessages,
        activeMessageId: buildMessageId("root"),
        previousSettlementGeneration: buildSettlementGeneration(4),
      },
      identity,
      context,
      createAppliedAck(context),
    );
    expect(applied).toBe(false);
  });
});

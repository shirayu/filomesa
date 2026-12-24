import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it } from "vitest";
import { registerLocalAction, resetLocalActionLedgerForTests } from "@/features/chat/sessions/chatLocalActionLedger";
import {
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import {
  registerLocalCanonicalHistorySync,
  resetLocalCanonicalHistorySyncForTest,
} from "@/features/chat/sessions/localCanonicalHistorySync";
import { createSessionChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import {
  buildActionId,
  buildMessageId,
  buildPartId,
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { CHAT_SESSION_CHANGED_MUTATION, DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { useChatState } from "../hooks/useChatState";
import { createRemotePresentationIdentity, REMOTE_PRESENTATION_PROVENANCE } from "./remotePresentationContract";
import { hasRetainedPartialHistoryFallback } from "./remotePresentationGraphShape";
import type { SessionHistorySyncMark } from "./useChatPageEffects.sessionHistory";
import { applySettledHistory } from "./useChatPageEffects.sessionHistory.presentationGate";
import { buildChatHistoryResponse, buildMessage, buildSessionResponse } from "./useChatPageEffects.testUtils";
import { useChatPendingRemotePresentation } from "./useChatPendingRemotePresentation";

const sessionId = buildSessionId("session-1");
const actionId = buildActionId("partial-action");
const answerId = buildMessageId("answer");
const boundaryKey = createSessionChatBoundaryKey(sessionId);
const root = buildMessage("root", null, "user", "question");
const partial: Message = {
  ...buildMessage("answer", "root", "assistant", "received"),
  parts: [
    { type: "reasoning", thinking: "thinking", id: buildPartId("local-reasoning") },
    { type: "text", text: "received", id: buildPartId("local-answer") },
  ],
  localPartialFailure: { sessionId, actionId },
};
const canonical: Message = {
  ...buildMessage("answer", "root", "assistant", "received complete answer"),
  parts: [
    { type: "reasoning", thinking: "thinking completed", id: buildPartId("server-reasoning") },
    { type: "text", text: "received complete answer", id: buildPartId("server-answer") },
  ],
};
const historyFor = (message: Message = canonical, settledActionId = actionId) =>
  buildChatHistoryResponse(buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }), [root, message], {
    settlement_generation: buildSettlementGeneration(2),
    selection: { kind: "selected-leaf", message_id: answerId },
    action_settlement: {
      action_id: settledActionId,
      action_kind: DURABLE_ACTION_KIND.SEND,
      revision: buildSessionRevision(2),
      settlement_generation: buildSettlementGeneration(2),
      selected_message_id: answerId,
      terminal_result: { ok: true },
    },
  });

describe("retained partial canonical convergence", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
    resetLocalActionLedgerForTests();
    resetLocalCanonicalHistorySyncForTest();
  });

  it.each([
    { label: "answer", parts: [{ type: "text", text: "received", id: buildPartId("local-answer") }] },
    { label: "reasoning", parts: [{ type: "reasoning", thinking: "thinking", id: buildPartId("local-reasoning") }] },
    { label: "reasoning and answer", parts: partial.parts },
  ] satisfies { label: string; parts: Message["parts"] }[])(
    "accepts extended $label with canonical part IDs",
    ({ parts }) => {
      const completedParts = parts.length === 1 && parts[0]?.type === "text" ? [canonical.parts[1]!] : canonical.parts;
      expect(
        hasRetainedPartialHistoryFallback(
          [root, { ...partial, parts }],
          answerId,
          historyFor({ ...canonical, parts: completedParts }),
        ),
      ).toBe(false);
    },
  );

  it.each([
    { label: "answer missing", parts: [canonical.parts[0]!] },
    { label: "answer rewritten", parts: [canonical.parts[0]!, { type: "text", text: "replacement" }] },
    { label: "reasoning missing", parts: [canonical.parts[1]!] },
    { label: "reasoning rewritten", parts: [{ type: "reasoning", thinking: "replacement" }, canonical.parts[1]!] },
    { label: "part order changed", parts: [canonical.parts[1]!, canonical.parts[0]!] },
  ] satisfies { label: string; parts: Message["parts"] }[])("protects $label", ({ parts }) => {
    expect(hasRetainedPartialHistoryFallback([root, partial], answerId, historyFor({ ...canonical, parts }))).toBe(
      true,
    );
  });

  it("protects a completed answer from another action", () => {
    expect(
      hasRetainedPartialHistoryFallback(
        [root, partial],
        answerId,
        historyFor(canonical, buildActionId("other-action")),
      ),
    ).toBe(true);
  });

  it("protects a completed answer outside the selected branch", () => {
    const history = historyFor();
    history.runtime_history.selection = { kind: "selected-leaf", message_id: root.id! };
    expect(hasRetainedPartialHistoryFallback([root, partial], answerId, history)).toBe(true);
  });

  it("protects a completed answer with a different parent", () => {
    expect(
      hasRetainedPartialHistoryFallback(
        [root, partial],
        answerId,
        historyFor({ ...canonical, parent_chat_message_id: null }),
      ),
    ).toBe(true);
  });

  it("protects content when the settled action identity is missing", () => {
    const history = historyFor();
    history.runtime_history.action_settlement = null;
    expect(hasRetainedPartialHistoryFallback([root, partial], answerId, history)).toBe(true);
  });

  it.each(["safe", "local-canonical", "title-only", "inline-edit", "dirty-save", "streaming"] as const)(
    "uses real tree/pending/revision consumers for %s canonical completion",
    (safety) => {
      registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
      seedSessionRevisionForTest(sessionId, 1);
      const history = historyFor();
      if (safety === "local-canonical") registerLocalCanonicalHistorySync(sessionId, history.runtime_history);
      const identity = createRemotePresentationIdentity(history.runtime_history);
      if (!identity) throw new Error("Expected settled identity");
      const lastSyncedSessionKeyRef: React.RefObject<SessionHistorySyncMark | null> = { current: null };
      const lastAppliedSettlementGenerationRef = {
        current: buildSettlementGeneration(safety === "title-only" ? 2 : 1),
      };
      const { result } = renderHook(() => ({
        state: useChatState(),
        pending: useChatPendingRemotePresentation({ sessionId }),
      }));
      act(() => {
        result.current.state.loadChatHistory([root, partial], answerId);
        result.current.pending.setPendingSnapshot({
          sessionId,
          identity,
          latestLeafId: answerId,
          provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
          displayHint: { kind: "generic" },
        });
      });
      let outcome: string | undefined;
      act(() => {
        outcome = applySettledHistory(
          identity,
          {
            sessionId,
            historyData: history,
            isLoading: safety === "streaming",
            boundaryKey,
            activeMessageId: answerId,
            visibleMessages: result.current.state.messages,
            lastSyncedSessionKeyRef,
            lastAppliedSettlementGenerationRef,
            crossTabSessionChangeHints: {
              current: new Map(safety === "safe" ? [] : [[sessionId, CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED]]),
            },
            loadChatHistory: result.current.state.loadChatHistory,
            pendingActiveMessageIdAfterDeleteRef: { current: undefined },
            preservedActiveMessageIdRef: { current: undefined },
            isFollowingRef: { current: true },
            pendingRemotePresentation: result.current.pending,
            dirtySaveBoundaryKeyRef: { current: safety === "dirty-save" ? boundaryKey : null },
            hasMessageEditDraftRef: { current: safety === "inline-edit" },
            justFinishedAwaitingReconciliationRef: { current: false },
          },
          {
            reconciliationTriggerReason: "event",
            settledIdentity: identity,
            episodeGeneration: buildReconciliationEpisodeGeneration(2),
          },
        );
      });
      if (safety === "safe" || safety === "local-canonical" || safety === "title-only") {
        expect(outcome).toBe("applied");
        expect(result.current.state.messages).toEqual([root, canonical]);
        expect(result.current.state.activeMessageId).toBe(answerId);
        expect(result.current.state.messages[1]).not.toHaveProperty("localPartialFailure");
        expect(result.current.pending.pendingSnapshot).toBeNull();
        expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(2));
        expect(lastAppliedSettlementGenerationRef.current).toBe(buildSettlementGeneration(2));
      } else {
        expect(outcome).toBe("pending");
        expect(result.current.state.messages).toEqual([root, partial]);
        expect(result.current.state.activeMessageId).toBe(answerId);
        expect(result.current.pending.pendingSnapshot?.identity).toEqual(identity);
        expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(1));
        expect(lastAppliedSettlementGenerationRef.current).toBe(buildSettlementGeneration(1));
        expect(lastSyncedSessionKeyRef.current).toBeNull();
      }
    },
  );
});

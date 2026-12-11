import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  getLocalActionLedgerEntryForTests,
  registerLocalAction,
  resetLocalActionLedgerForTests,
} from "@/features/chat/sessions/chatLocalActionLedger";
import {
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "@/features/chat/sessions/chatSaveCoordinator";
import {
  buildActionId,
  buildMessageId,
  buildSessionId,
  buildSessionRevision,
} from "@/test/utils/semantic-type-builders";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import type { RuntimeHistoryActionSettlement } from "@/types/api/types.gen";
import { trustedSettlementGeneration } from "@/types/semantic-types.gen";
import { useChatPageEffects } from "./useChatPageEffects";
import {
  buildChatHistoryResponse,
  buildMessage,
  buildSessionResponse,
  createMockPendingRemotePresentation,
  createParams,
  type EffectParams,
  setupDomEffectTestEnv,
  teardownDomEffectTestEnv,
} from "./useChatPageEffects.testUtils";

const sessionId = buildSessionId("session-1");
const localActionId = buildActionId("local-action-1");

const messages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "old assistant"),
];
// A same-tab edit-and-resubmit-style branch change: a new sibling branch supersedes "child1",
// exactly the shape that a cross-tab remote update would also produce. Only the origin evidence
// (matching local ledger + backend cause) may distinguish the two; trigger reason must not.
const supersedingBranchMessages = [
  buildMessage("root", null, "user", "root"),
  buildMessage("child1", "root", "assistant", "old assistant"),
  { ...buildMessage("sibling-user", "root", "user", "edited prompt"), created_at: "2026-02-20T00:01:00Z" },
  {
    ...buildMessage("sibling-assistant", "sibling-user", "assistant", "edited answer"),
    created_at: "2026-02-20T00:01:01Z",
  },
];

const localActionSettlement = (): RuntimeHistoryActionSettlement => ({
  action_id: localActionId,
  action_kind: DURABLE_ACTION_KIND.EDIT_SUBMIT,
  revision: buildSessionRevision(2),
  settlement_generation: trustedSettlementGeneration(2),
  selected_message_id: buildMessageId("sibling-assistant"),
  terminal_result: { ok: true },
});

// Every fetch trigger this reconciliation subsystem currently recognizes (see
// runtimeReconciliationFacade.ts's ReconciliationTriggerReason). Trigger reason must never gate
// whether a matching local-proven settlement is allowed to apply immediately.
const TRIGGER_REASONS = [
  "route",
  "reconnect",
  "visible",
  "event",
  "probe",
  "mutation-completion",
  "stop-complete",
  "local-stream",
] as const;

describe("presentation origin: local-proven settlement applies regardless of overlapping trigger reason", () => {
  beforeEach(() => {
    setupDomEffectTestEnv();
    resetChatSaveCoordinatorForTest();
    resetLocalActionLedgerForTests();
  });

  afterEach(() => {
    teardownDomEffectTestEnv();
  });

  it.each(TRIGGER_REASONS)(
    "does not create a pending-remote indicator when trigger=%s overlaps a same-tab branch-changing action this tab's ledger proves it caused",
    (triggerReason) => {
      registerLocalAction(sessionId, localActionId, DURABLE_ACTION_KIND.EDIT_SUBMIT);

      const pendingRemotePresentation = createMockPendingRemotePresentation();
      const params = createParams({
        isLoading: false,
        sessionId,
        currentSessionId: sessionId,
        allMessages: messages,
        activeMessageId: buildMessageId("child1"),
        historyData: buildChatHistoryResponse(
          buildSessionResponse(sessionId, { revision: buildSessionRevision(1) }),
          messages,
        ),
        isFollowingRef: { current: true },
        pendingRemotePresentation,
      });
      const { rerender } = renderHook((nextParams: EffectParams) => useChatPageEffects(nextParams), {
        initialProps: params,
      });
      seedSessionRevisionForTest(sessionId, 1);
      vi.advanceTimersByTime(20);
      vi.mocked(params.loadChatHistory).mockClear();

      // The fetch trigger for this refetch happens to be an unrelated same-tab or cross-tab
      // signal (focus/visibility/event/route/etc) racing the actual completion of this tab's own
      // action; historyData.runtime_reconciliation_reason records that raw trigger, but it must
      // not be consulted for origin.
      rerender({
        ...params,
        historyData: {
          ...buildChatHistoryResponse(
            buildSessionResponse(sessionId, { revision: buildSessionRevision(2) }),
            supersedingBranchMessages,
            {
              settlement_generation: trustedSettlementGeneration(2),
              selection: { kind: "selected-leaf", message_id: buildMessageId("sibling-assistant") },
              action_settlement: localActionSettlement(),
            },
          ),
          runtime_reconciliation_reason: triggerReason,
        },
      });
      vi.advanceTimersByTime(20);

      expect(pendingRemotePresentation.setPendingSnapshot).not.toHaveBeenCalled();
      expect(params.loadChatHistory).toHaveBeenCalledWith(
        expect.arrayContaining([expect.objectContaining({ id: buildMessageId("sibling-assistant") })]),
        buildMessageId("sibling-assistant"),
      );
      expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(2));
      expect(getLocalActionLedgerEntryForTests(sessionId)).toBeUndefined();
    },
  );
});

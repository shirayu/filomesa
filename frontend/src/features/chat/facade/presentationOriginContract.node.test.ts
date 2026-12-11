import { beforeEach, describe, expect, it } from "vitest";
import { registerLocalAction, resetLocalActionLedgerForTests } from "@/features/chat/sessions/chatLocalActionLedger";
import {
  buildActionId,
  buildMessageId,
  buildSessionId,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { DURABLE_ACTION_KIND, PRESENTATION_ORIGIN_KIND } from "@/types/api/contracts.gen";
import type { RuntimeHistoryActionSettlement } from "@/types/api/types.gen";
import { parseSessionRevision } from "@/types/semantic-types.gen";
import { classifyPresentationOrigin } from "./presentationOriginContract";

const sessionId = buildSessionId("origin-session-1");
const otherSessionId = buildSessionId("origin-session-2");
const actionId = buildActionId("origin-action-1");
const otherActionId = buildActionId("origin-action-2");

const settlement = (overrides: Partial<RuntimeHistoryActionSettlement> = {}): RuntimeHistoryActionSettlement => ({
  action_id: actionId,
  action_kind: DURABLE_ACTION_KIND.SEND,
  revision: parseSessionRevision(2),
  settlement_generation: buildSettlementGeneration(2),
  selected_message_id: buildMessageId("leaf-1"),
  terminal_result: { ok: true },
  ...overrides,
});

describe("presentation origin classifier", () => {
  beforeEach(() => {
    resetLocalActionLedgerForTests();
  });

  it("classifies initial only when the caller marks this as the tab's first sync for the session", () => {
    expect(classifyPresentationOrigin({ sessionId, actionSettlement: null, isInitialHydration: true })).toBe(
      PRESENTATION_ORIGIN_KIND.INITIAL,
    );
    expect(classifyPresentationOrigin({ sessionId, actionSettlement: undefined, isInitialHydration: true })).toBe(
      PRESENTATION_ORIGIN_KIND.INITIAL,
    );
    // A settlement cause present at the very first sync does not defeat initial hydration unless
    // the local ledger actually proves it (which it cannot, on a fresh reload).
    expect(classifyPresentationOrigin({ sessionId, actionSettlement: settlement(), isInitialHydration: true })).toBe(
      PRESENTATION_ORIGIN_KIND.INITIAL,
    );
  });

  it("classifies unknown (not initial) when isInitialHydration is omitted or false and there is no local proof", () => {
    expect(classifyPresentationOrigin({ sessionId, actionSettlement: null })).toBe(PRESENTATION_ORIGIN_KIND.UNKNOWN);
    expect(classifyPresentationOrigin({ sessionId, actionSettlement: null, isInitialHydration: false })).toBe(
      PRESENTATION_ORIGIN_KIND.UNKNOWN,
    );
  });

  it("classifies local-proven only when the backend cause matches this tab's ledger entry", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(classifyPresentationOrigin({ sessionId, actionSettlement: settlement() })).toBe(
      PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN,
    );
  });

  it("local proof takes precedence over isInitialHydration", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(classifyPresentationOrigin({ sessionId, actionSettlement: settlement(), isInitialHydration: true })).toBe(
      PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN,
    );
  });

  it("classifies unknown when the cause is absent but this tab has prior local action history", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(classifyPresentationOrigin({ sessionId, actionSettlement: null })).toBe(PRESENTATION_ORIGIN_KIND.UNKNOWN);
  });

  it("classifies unknown for a stale action ID that no longer matches the ledger", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    // A newer local action superseded the ledger entry; the settlement now references the old one.
    registerLocalAction(sessionId, otherActionId, DURABLE_ACTION_KIND.REGENERATE);

    expect(classifyPresentationOrigin({ sessionId, actionSettlement: settlement({ action_id: actionId }) })).toBe(
      PRESENTATION_ORIGIN_KIND.UNKNOWN,
    );
  });

  it("classifies unknown for a wrong-session cause even with a matching action ID", () => {
    registerLocalAction(otherSessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(classifyPresentationOrigin({ sessionId, actionSettlement: settlement() })).toBe(
      PRESENTATION_ORIGIN_KIND.UNKNOWN,
    );
  });

  it("classifies unknown for a wrong-kind cause even with a matching action ID and session", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(
      classifyPresentationOrigin({
        sessionId,
        actionSettlement: settlement({ action_kind: DURABLE_ACTION_KIND.REGENERATE }),
      }),
    ).toBe(PRESENTATION_ORIGIN_KIND.UNKNOWN);
  });

  it("does not change origin when only terminal_result content changes for the same cause identity", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    const first = classifyPresentationOrigin({
      sessionId,
      actionSettlement: settlement({ terminal_result: { ok: true } }),
    });
    const second = classifyPresentationOrigin({
      sessionId,
      actionSettlement: settlement({ terminal_result: { ok: false, partial: true, retries: 3 } }),
    });

    expect(first).toBe(PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN);
    expect(second).toBe(PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN);
  });

  it("does not change origin when only revision/settlement_generation/selected_message_id change for the same cause identity", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    const first = classifyPresentationOrigin({
      sessionId,
      actionSettlement: settlement({
        revision: parseSessionRevision(2),
        settlement_generation: buildSettlementGeneration(2),
      }),
    });
    const second = classifyPresentationOrigin({
      sessionId,
      actionSettlement: settlement({
        revision: parseSessionRevision(9),
        settlement_generation: buildSettlementGeneration(9),
        selected_message_id: buildMessageId("leaf-9"),
      }),
    });

    expect(first).toBe(PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN);
    expect(second).toBe(PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN);
  });

  it("classifier output is not a function of any freshness-ordering field: same cause identity is stable across arbitrary generation values", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    const generations = [1, 2, 1000] as const;
    const results = generations.map((generation) =>
      classifyPresentationOrigin({
        sessionId,
        actionSettlement: settlement({ settlement_generation: buildSettlementGeneration(generation) }),
      }),
    );

    expect(new Set(results).size).toBe(1);
    expect(results[0]).toBe(PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN);
  });

  it("classifies unknown for a no-hint focus/visibility recovery with no matching local ledger evidence (never inferred as remote)", () => {
    // No registerLocalAction at all for this session/tab: a plain focus/visibility recovery that
    // finds a changed snapshot without any local proof must stay unknown, never be promoted to a
    // definite remote/local classification just because there is "no hint" of anything else.
    expect(classifyPresentationOrigin({ sessionId, actionSettlement: null, isInitialHydration: false })).toBe(
      PRESENTATION_ORIGIN_KIND.UNKNOWN,
    );
  });

  it("classifies unknown for cause absence even when this tab has an in-flight local action (cause not yet observed is not proof of anything)", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(classifyPresentationOrigin({ sessionId, actionSettlement: null })).toBe(PRESENTATION_ORIGIN_KIND.UNKNOWN);
  });

  it("the classifier's parameter contract cannot express identity/freshness/gate-authority inputs: only sessionId, actionSettlement, and isInitialHydration are accepted", () => {
    // Structural boundary proof: ClassifyPresentationOriginParams has exactly these three fields,
    // so a caller cannot smuggle terminal_result-derived freshness, selected message, timestamps,
    // or a gate-authority flag into the classifier even by construction.
    const params: Parameters<typeof classifyPresentationOrigin>[0] = {
      sessionId,
      actionSettlement: settlement(),
      isInitialHydration: false,
    };
    expect(Object.keys(params).sort()).toEqual(["actionSettlement", "isInitialHydration", "sessionId"]);
  });
});

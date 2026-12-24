import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CHAT_SESSION_CHANGED_MUTATION } from "@/services/crossTabEvents";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildActionId, buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import {
  DURABLE_ACTION_KIND,
  RUNTIME_CONTRACT_VERSION,
  type RuntimeTerminalHandoff,
  SERVER_ERROR_CODE,
} from "@/types/api/contracts.gen";
import type { ChatMessageResponse, RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import {
  type MessageId,
  type SessionId,
  trustedSessionRevision,
  trustedSettlementGeneration,
} from "@/types/semantic-types.gen";
import { syncSessionHistoryState } from "../facade/useChatPageEffects.sessionHistory";
import type { ChatHistoryResponse } from "./chatHistoryQueryTypes";
import { registerLocalAction, resetLocalActionLedgerForTests } from "./chatLocalActionLedger";
import {
  getExpectedSessionRevision,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
} from "./chatSaveCoordinator";
import { cancelReconciliation, resetRuntimeReconciliationFacadeForTests } from "./runtimeReconciliationFacade";
import { runReconciliationTrigger } from "./runtimeReconciliationFacade.request";
import { acceptingApply } from "./runtimeReconciliationFacade.test-helpers";
import {
  isPersistedMutationGateClosed,
  notifyRuntimeUpgradeRequired,
  resetRuntimeUpgradeOwnerForTests,
} from "./runtimeReconciliationUpgradeOwner";

/**
 * Acceptance tests for the reconciliation owner contract: total terminal handoff count, mismatch
 * deduplication, mutation gate close, and late-result non-effect, routed
 * through the production caller chain
 * (facade -> chatSaveCoordinator revision commit -> persisted mutation gate),
 * not just the facade-unit level already covered by
 * runtimeReconciliationFacade.test.ts and
 * runtimeReconciliationUpgradeOwner.test.ts.
 *
 * These checks use the generated RuntimeTerminalHandoff union for the closed
 * terminal-kind contract and the explicit before/after page-effect snapshots
 * for the late-result non-effect contract. They are frontend owner contracts,
 * not a re-derivation of the facade's internal logic.
 */

const sessionId = buildSessionId("00000000-0000-4000-8000-000000000010");
const messageId = buildMessageId("00000000-0000-4000-8000-000000000020");
const preservedMessageId = buildMessageId("00000000-0000-4000-8000-000000000021");
const pendingDeleteMessageId = buildMessageId("00000000-0000-4000-8000-000000000022");

const historyMessageFor = (revision: number): ChatMessageResponse => ({
  id: messageId,
  role: "assistant",
  parts: [{ type: "text", text: `revision ${revision}` }],
  session_id: sessionId,
  user_id: null,
  parent_chat_message_id: null,
  continuation_source_message_id: null,
  deleted_source_message_id: null,
  edited_source_message_id: null,
  created_at: "2026-01-01T00:00:00.000Z",
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
});

const settledPayload = (revision = 2, generation = 3): RuntimeHistorySettledResponse =>
  createInvalidPayload<RuntimeHistorySettledResponse>({
    status: "settled",
    session_id: sessionId,
    revision: trustedSessionRevision(revision),
    settlement_generation: trustedSettlementGeneration(generation),
    selection: { kind: "empty" },
    messages: [historyMessageFor(revision)],
    workflow_history: [],
  });

const selectedLeafSettledPayload = (
  messageId: MessageId,
  revision = 2,
  generation = 3,
  actionSettlement?: RuntimeHistorySettledResponse["action_settlement"],
): RuntimeHistorySettledResponse =>
  createInvalidPayload<RuntimeHistorySettledResponse>({
    ...settledPayload(revision, generation),
    selection: { kind: "selected-leaf", message_id: messageId },
    action_settlement: actionSettlement,
  });

const historyResponseFor = (settled: RuntimeHistorySettledResponse): ChatHistoryResponse =>
  createInvalidPayload<ChatHistoryResponse>({
    export_info: { format_version: "5.0", exported_at: "2026-01-01T00:00:00.000Z" },
    session: { id: settled.session_id, title: null, revision: settled.revision },
    runtime_history: settled,
    runtime_reconciliation_reason: "mutation-completion",
    workflow_execution_history: { entries: [], next_cursor: null },
  });

const runtimeVersionMismatchError = () => ({
  detail: "runtime contract version mismatch",
  error_id: "11111111-1111-4111-8111-111111111111",
  error_code: SERVER_ERROR_CODE.RUNTIME_CONTRACT_VERSION_MISMATCH,
  category: "server",
  status: 500,
  workflow_error_policy: null,
});

type PageEffectHarness = ReturnType<typeof createPageEffectHarness>;

const createPageEffectHarness = (options?: { pendingDelete?: MessageId | null | undefined }) => {
  let currentSessionId: SessionId | undefined = sessionId;
  let loadedMessages: ChatMessageResponse[] = [historyMessageFor(1)];
  let activeId: MessageId | null | undefined = preservedMessageId;
  const pendingDelete = options?.pendingDelete;

  return {
    clearChat: vi.fn(() => {
      loadedMessages = [];
    }),
    setCurrentSessionId: vi.fn((id: SessionId | undefined) => {
      currentSessionId = id;
    }),
    loadChatHistory: vi.fn((messages: ChatMessageResponse[], nextActiveId?: MessageId | null) => {
      loadedMessages = messages;
      activeId = nextActiveId;
    }),
    pendingActiveMessageIdAfterDeleteRef: { current: pendingDelete },
    preservedActiveMessageIdRef: { current: preservedMessageId },
    historyLoadFrameRef: { current: null },
    lastSyncedSessionKeyRef: { current: null },
    crossTabSessionChangeHints: { current: new Map([[sessionId, CHAT_SESSION_CHANGED_MUTATION.SAVED]]) },
    state: () => ({
      activeId,
      currentSessionId,
      gateClosed: isPersistedMutationGateClosed(),
      loadedMessages,
    }),
  };
};

const pageEffectSnapshot = (harness: PageEffectHarness) => ({
  activeId: harness.state().activeId,
  currentSessionId: harness.state().currentSessionId,
  crossTabHintPending: harness.crossTabSessionChangeHints.current.has(sessionId),
  gateClosed: harness.state().gateClosed,
  loadedMessages: harness.state().loadedMessages,
  pendingDeleteId: harness.pendingActiveMessageIdAfterDeleteRef.current,
  preservedId: harness.preservedActiveMessageIdRef.current,
});

/**
 * Production caller harness: getRuntimeBackedChatHistory's facade call still uses
 * a no-op apply, then the chat page history owner applies a settled
 * ChatHistoryResponse through syncSessionHistoryState. Late/non-settled facade
 * outcomes must stop before this page-effect boundary.
 */
const runProductionReconciliationAndSyncPageState = async (
  fetch: (sessionId: SessionId) => Promise<unknown>,
  harness: PageEffectHarness,
): Promise<{ committed: boolean }> => {
  const outcome = await runReconciliationTrigger(sessionId, "route", {
    apply: acceptingApply,
    fetch,
  });
  if (outcome.kind !== "settled") {
    return { committed: false };
  }
  syncSessionHistoryState({
    sessionId,
    isTempMode: false,
    isLoading: false,
    historyData: historyResponseFor(outcome.payload),
    clearChat: harness.clearChat,
    setCurrentSessionId: harness.setCurrentSessionId,
    loadChatHistory: harness.loadChatHistory,
    pendingActiveMessageIdAfterDeleteRef: harness.pendingActiveMessageIdAfterDeleteRef,
    preservedActiveMessageIdRef: harness.preservedActiveMessageIdRef,
    historyLoadFrameRef: harness.historyLoadFrameRef,
    lastSyncedSessionKeyRef: harness.lastSyncedSessionKeyRef,
    crossTabSessionChangeHints: harness.crossTabSessionChangeHints,
  });
  return { committed: true };
};

beforeEach(() => {
  resetChatSaveCoordinatorForTest();
  resetLocalActionLedgerForTests();
  if (typeof window !== "undefined") {
    vi.spyOn(window, "requestAnimationFrame").mockImplementation((callback: FrameRequestCallback) => {
      callback(0);
      return 1;
    });
    vi.spyOn(window, "cancelAnimationFrame").mockImplementation(() => undefined);
  }
});

afterEach(() => {
  resetRuntimeReconciliationFacadeForTests();
  resetRuntimeUpgradeOwnerForTests();
  resetChatSaveCoordinatorForTest();
  vi.restoreAllMocks();
});

describe("frontend.handoff-upgrade: total terminal handoff count across the closed owner set", () => {
  it("hands each of the five terminal kinds to its final owner exactly once, matching the closed RuntimeTerminalHandoff union", async () => {
    // Oracle: frontend.handoff-upgrade authoritative_contract - "Auth, session, upgrade,
    // contract, and exhausted terminal results => Each reaches its final owner exactly
    // once". RuntimeTerminalHandoff (contracts.gen.ts) is the independently generated
    // closed union this test's kind set is checked against, not a value re-derived from
    // the facade under test.
    const handoffsByKind = new Map<RuntimeTerminalHandoff["kind"], number>();
    const recordHandoff = (handoff: RuntimeTerminalHandoff) => {
      handoffsByKind.set(handoff.kind, (handoffsByKind.get(handoff.kind) ?? 0) + 1);
    };

    const authSessionId = buildSessionId("00000000-0000-4000-8000-000000000011");
    const authOutcome = await runReconciliationTrigger(authSessionId, "route", {
      apply: acceptingApply,
      fetch: vi.fn().mockRejectedValue({ error_code: "AUTH_REQUIRED", category: "auth", status: 401 }),
    });
    if (authOutcome.kind === "terminal-handoff") recordHandoff(authOutcome.handoff);

    const goneSessionId = buildSessionId("00000000-0000-4000-8000-000000000012");
    const sessionGoneOutcome = await runReconciliationTrigger(goneSessionId, "route", {
      apply: acceptingApply,
      fetch: vi.fn().mockRejectedValue({ error_code: "NOT_FOUND", category: "server", status: 404 }),
    });
    if (sessionGoneOutcome.kind === "terminal-handoff") recordHandoff(sessionGoneOutcome.handoff);

    const upgradeSessionId = buildSessionId("00000000-0000-4000-8000-000000000013");
    const upgradeOutcome = await runReconciliationTrigger(upgradeSessionId, "route", {
      apply: acceptingApply,
      fetch: vi.fn().mockRejectedValue(runtimeVersionMismatchError()),
    });
    if (upgradeOutcome.kind === "terminal-handoff") recordHandoff(upgradeOutcome.handoff);

    const contractSessionId = buildSessionId("00000000-0000-4000-8000-000000000014");
    const contractOutcome = await runReconciliationTrigger(contractSessionId, "route", {
      apply: acceptingApply,
      fetch: vi.fn().mockResolvedValue({ status: "not-a-real-shape" }),
    });
    if (contractOutcome.kind === "terminal-handoff") recordHandoff(contractOutcome.handoff);

    const exhaustedSessionId = buildSessionId("00000000-0000-4000-8000-000000000015");
    const exhaustedOutcome = await runReconciliationTrigger(exhaustedSessionId, "route", {
      apply: acceptingApply,
      fetch: vi.fn().mockRejectedValue(new TypeError("offline")),
      sleep: vi.fn().mockResolvedValue(undefined),
    });
    if (exhaustedOutcome.kind === "terminal-handoff") recordHandoff(exhaustedOutcome.handoff);

    // Consolidated single check across the whole closed set, not five scattered
    // per-kind assertions: every kind the union declares must appear exactly once.
    const expectedKinds: RuntimeTerminalHandoff["kind"][] = [
      "auth-required",
      "session-gone",
      "upgrade-required",
      "contract-failure",
      "transient-exhausted",
    ];
    expect([...handoffsByKind.keys()].sort()).toEqual([...expectedKinds].sort());
    for (const kind of expectedKinds) {
      expect(handoffsByKind.get(kind)).toBe(1);
    }
  });
});

describe("frontend.handoff-upgrade: mismatch dedup + persisted mutation gate close, integrated through the real caller chain", () => {
  it("closes the gate on the first upgrade-required handoff from the facade and blocks a real persisted mutation; a duplicate report does not re-open or re-notify a fresh handoff", async () => {
    // Independent oracle: frontend.handoff-upgrade - "Upgrade preserves expected
    // version, deduplicates by version, and closes all persisted mutation gates".
    // Unlike chatSaveCoordinator.persistedMutationGate.test.ts (which calls
    // notifyRuntimeUpgradeRequired directly) and
    // runtimeReconciliationUpgradeOwner.test.ts (which never touches
    // chatSaveCoordinator), this drives the mismatch through the real facade
    // transport path (classifyTerminalError in runtimeReconciliationAttempt.ts)
    // and checks the resulting gate against a real runPersistedSessionMutation call.
    expect(isPersistedMutationGateClosed()).toBe(false);

    const firstFetch = vi.fn().mockRejectedValue(runtimeVersionMismatchError());
    const firstOutcome = await runReconciliationTrigger(sessionId, "route", {
      apply: acceptingApply,
      fetch: firstFetch,
    });
    expect(firstOutcome).toEqual({
      kind: "terminal-handoff",
      handoff: { kind: "upgrade-required", expected_version: RUNTIME_CONTRACT_VERSION },
      cause: runtimeVersionMismatchError(),
    });
    expect(isPersistedMutationGateClosed()).toBe(true);

    const persistedMutation = vi.fn().mockResolvedValue("should-not-run");
    await expect(runPersistedSessionMutation(sessionId, persistedMutation)).rejects.toThrow(
      "Persisted mutation gate is closed after a runtime upgrade-required handoff",
    );
    expect(persistedMutation).not.toHaveBeenCalled();

    // A repeated mismatch for the SAME session/version from the facade must dedupe:
    // no fresh terminal-handoff, gate stays closed (not toggled), persisted mutations
    // stay blocked rather than being newly re-evaluated as a second handoff.
    const secondSessionId = buildSessionId("00000000-0000-4000-8000-000000000016");
    const secondFetch = vi.fn().mockRejectedValue(runtimeVersionMismatchError());
    const secondOutcome = await runReconciliationTrigger(secondSessionId, "route", {
      apply: acceptingApply,
      fetch: secondFetch,
    });
    expect(secondOutcome).toEqual({
      kind: "duplicate-upgrade-required",
      expected_version: RUNTIME_CONTRACT_VERSION,
    });
    expect(isPersistedMutationGateClosed()).toBe(true);
    await expect(runPersistedSessionMutation(secondSessionId, vi.fn())).rejects.toThrow(
      "Persisted mutation gate is closed after a runtime upgrade-required handoff",
    );
  });
});

describe("frontend.late-result: late settled result after abort has no page-effect side effects", () => {
  it("does not mutate tree, selection, revision, cache hint, or gate when a facade result arrives after cancelReconciliation", async () => {
    // Independent oracle: frontend.late-result - "Late cache or transport result
    // after stop, departure, unmount, hidden, new stream, or upgrade => The result
    // is rejected by generation and ownership; Tree, selection, revision, cache,
    // and gate remain unchanged."
    const harness = createPageEffectHarness({ pendingDelete: pendingDeleteMessageId });
    const before = pageEffectSnapshot(harness);
    let resolveFetch: (value: unknown) => void = () => undefined;
    const fetch = vi.fn().mockImplementation(() => new Promise((resolve) => (resolveFetch = resolve)));

    const pending = runProductionReconciliationAndSyncPageState(fetch, harness);
    cancelReconciliation(sessionId);
    resolveFetch(settledPayload(9));

    const result = await pending;
    expect(result.committed).toBe(false);
    expect(harness.loadChatHistory).not.toHaveBeenCalled();
    expect(harness.clearChat).not.toHaveBeenCalled();
    expect(harness.setCurrentSessionId).not.toHaveBeenCalled();
    expect(pageEffectSnapshot(harness)).toEqual(before);
    expect(() => getExpectedSessionRevision(sessionId)).toThrow("Chat session revision is unknown");
  });

  it("applies tree, selection, revision, and cache-hint consumption for a live result through the same page-effect owner", async () => {
    const harness = createPageEffectHarness();
    const fetch = vi.fn().mockResolvedValue(settledPayload(7));

    const result = await runProductionReconciliationAndSyncPageState(fetch, harness);

    expect(result.committed).toBe(true);
    expect(getExpectedSessionRevision(sessionId)).toBe(trustedSessionRevision(7));
    expect(harness.loadChatHistory).toHaveBeenCalledWith([historyMessageFor(7)], null);
    expect(harness.pendingActiveMessageIdAfterDeleteRef.current).toBeUndefined();
    expect(harness.preservedActiveMessageIdRef.current).toBeUndefined();
    expect(harness.crossTabSessionChangeHints.current.has(sessionId)).toBe(false);
    expect(isPersistedMutationGateClosed()).toBe(false);
  });

  it("applies same-tab terminal selected leaf instead of preserving the pre-terminal branch: same-tab-terminal-selection-continuity", async () => {
    const terminalMessageId = messageId;
    const terminalActionId = buildActionId("00000000-0000-4000-8000-000000000030");
    registerLocalAction(sessionId, terminalActionId, DURABLE_ACTION_KIND.SEND);
    const terminalPayload = selectedLeafSettledPayload(terminalMessageId, 8, 3, {
      action_id: terminalActionId,
      action_kind: DURABLE_ACTION_KIND.SEND,
      revision: trustedSessionRevision(8),
      settlement_generation: trustedSettlementGeneration(3),
      selected_message_id: terminalMessageId,
      terminal_result: { ok: true },
    });
    const harness = createPageEffectHarness();
    const fetch = vi.fn().mockResolvedValue(terminalPayload);

    const result = await runProductionReconciliationAndSyncPageState(fetch, harness);

    expect(result.committed).toBe(true);
    expect(harness.loadChatHistory).toHaveBeenCalledWith([historyMessageFor(8)], terminalMessageId);
    expect(harness.preservedActiveMessageIdRef.current).toBeUndefined();
    expect(harness.crossTabSessionChangeHints.current.has(sessionId)).toBe(true);
  });

  it("does not let a late result overwrite state already committed by a newer, live page-effect result", async () => {
    const harness = createPageEffectHarness();
    // First: a live result commits revision 5.
    await runProductionReconciliationAndSyncPageState(vi.fn().mockResolvedValue(settledPayload(5)), harness);
    expect(getExpectedSessionRevision(sessionId)).toBe(trustedSessionRevision(5));
    const afterLiveApply = pageEffectSnapshot(harness);

    // Then: a late/aborted attempt for a stale lower revision must not regress it,
    // even though this call uses the same facade-to-page-effect harness.
    // The facade resolves runReconciliationTrigger's promise (via onOutcome) inside
    // deliverResult, which runs before runEpisode's own promise chain reaches its
    // .finally() cleanup of episode.inFlight. Awaiting the first call's *outcome*
    // therefore does not guarantee episode.inFlight has been cleared yet; flush the
    // macrotask queue so the next trigger below observes an idle episode rather than
    // silently deferring behind the just-finished one.
    await new Promise((resolve) => setTimeout(resolve, 0));

    let resolveStaleFetch: (value: unknown) => void = () => undefined;
    const staleFetch = vi.fn().mockImplementation(() => new Promise((resolve) => (resolveStaleFetch = resolve)));
    const pending = runProductionReconciliationAndSyncPageState(staleFetch, harness);
    cancelReconciliation(sessionId);
    resolveStaleFetch(settledPayload(2));

    const result = await pending;
    expect(result.committed).toBe(false);
    expect(pageEffectSnapshot(harness)).toEqual(afterLiveApply);
    expect(getExpectedSessionRevision(sessionId)).toBe(trustedSessionRevision(5));
  });
});

describe("runtime reconciliation acceptance mutation coverage", () => {
  // Model: the existing "runtime reconciliation facade mutation coverage" describe
  // block in runtimeReconciliationFacade.test.ts. These document, at the
  // integrated/caller level, the exact oracle a priority/ack/generation mutation
  // must break. Each assertion is intentionally mutation-sensitive to the corresponding
  // production check.

  it("fails if a late result were allowed to commit revision after cancellation (priority: owner-cancellation must beat a ready settled result)", async () => {
    let resolveFetch: (value: unknown) => void = () => undefined;
    const fetch = vi.fn().mockImplementation(() => new Promise((resolve) => (resolveFetch = resolve)));

    const harness = createPageEffectHarness();
    const pending = runProductionReconciliationAndSyncPageState(fetch, harness);
    cancelReconciliation(sessionId);
    resolveFetch(settledPayload(4));
    await pending;

    // If deliverResult's post-apply staleness re-check (runtimeReconciliationFacade.ts)
    // were removed, this would observe a committed revision of 4 instead of "unknown".
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
  });

  it("fails if a duplicate upgrade-required report were treated as a fresh handoff (ack/dedup: only the first report per version hands off)", async () => {
    resetRuntimeUpgradeOwnerForTests();
    const first = notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);
    const second = notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);

    // If notifyRuntimeUpgradeRequired compared against "ever notified" instead of the
    // last notified version, `second` would still correctly be false here; the
    // regression this guards is a version-insensitive dedup key, which is why the
    // paired unit test in runtimeReconciliationUpgradeOwner.test.ts intentionally
    // narrates the mutation. This acceptance-level copy additionally asserts the gate
    // observed by the real chatSaveCoordinator stays closed across both reports.
    expect(first).toBe(true);
    expect(second).toBe(false);
    expect(isPersistedMutationGateClosed()).toBe(true);
  });

  it("fails if the persisted mutation gate did not block a real mutation immediately after the first handoff (generation: gate state must be observed synchronously by the next caller)", async () => {
    resetRuntimeUpgradeOwnerForTests();
    resetChatSaveCoordinatorForTest();
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);

    const mutation = vi.fn().mockResolvedValue("unreachable");
    await expect(runPersistedSessionMutation(sessionId, mutation)).rejects.toThrow(
      "Persisted mutation gate is closed after a runtime upgrade-required handoff",
    );
    expect(mutation).not.toHaveBeenCalled();
  });
});

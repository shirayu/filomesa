import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  getLocalActionLedgerEntryForTests,
  hasMatchingLocalAction,
  registerLocalAction,
  resetLocalActionLedgerForTests,
} from "@/features/chat/sessions/chatLocalActionLedger";
import { buildActionId, buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { runStopMessage, type StopTarget } from "./useChatStreaming.stop";

const sessionId = buildSessionId("session-1");
const actionId = buildActionId("action-1");
const assistantMessageId = buildMessageId("assistant-1");

describe("runStopMessage <-> local action ledger wiring", () => {
  const makeDeps = (
    overrides: Partial<Parameters<typeof runStopMessage>[0]> = {},
  ): Parameters<typeof runStopMessage>[0] => {
    let pinnedStopTarget: StopTarget | null = overrides.pinnedStopTarget ?? null;
    const defaults: Parameters<typeof runStopMessage>[0] = {
      currentSessionId: sessionId,
      streamingMessageId: assistantMessageId,
      streamingActionId: actionId,
      pinnedStopTarget,
      getPinnedStopTarget: vi.fn(() => pinnedStopTarget),
      setStopState: vi.fn(),
      setPinnedStopTarget: vi.fn((target: StopTarget | null) => {
        pinnedStopTarget = target;
      }),
      stopStream: vi.fn(),
      abortLocalStream: vi.fn(),
      onSessionGone: vi.fn(),
      onStopError: vi.fn(),
      onStopPersistedActionOutcome: vi.fn(),
      queryClient: new QueryClient(),
    };
    return { ...defaults, ...overrides };
  };

  beforeEach(() => {
    resetLocalActionLedgerForTests();
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
  });

  it("keeps the ledger entry alive (marks awaiting-settlement) once Stop is requested, instead of clearing it", async () => {
    const deps = makeDeps({
      stopStream: vi.fn(() => new Promise(() => undefined)),
    });

    void runStopMessage(deps);
    await Promise.resolve();

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
    expect(getLocalActionLedgerEntryForTests(sessionId)?.state).toBe("awaiting-settlement");
  });

  it("keeps the ledger entry until the accepted runtime-history apply after terminal-complete", async () => {
    const deps = makeDeps({
      stopStream: vi.fn().mockResolvedValue({
        status: "terminal-complete",
        action_id: actionId,
        action_kind: "send",
        session_id: sessionId,
        revision: trustedSessionRevision(3),
        settlement_generation: 1,
        selection_kind: "selected_leaf",
        selected_message_id: assistantMessageId,
        terminal_result: { status: "persisted", partial: true },
      }),
    });

    await runStopMessage(deps);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
    expect(getLocalActionLedgerEntryForTests(sessionId)?.state).toBe("awaiting-settlement");
  });

  it("clears the ledger entry on a definitive session-deleted failure", async () => {
    const deps = makeDeps({
      stopStream: vi.fn().mockResolvedValue({
        status: "terminal-session-deleted",
        session_id: sessionId,
      }),
    });

    await runStopMessage(deps);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });

  it("keeps the ledger entry (does not clear) while stop is merely pending/retryable", async () => {
    const deps = makeDeps({
      stopStream: vi.fn().mockResolvedValue({
        status: "stop-pending",
        action_id: actionId,
        retry_deadline_utc: new Date(Date.now() + 1000).toISOString(),
        minimum_retry_after_ms: 1000,
      }),
    });

    await runStopMessage(deps);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
  });

  it("keeps the ledger entry across a transient stop API rejection (not a definitive failure)", async () => {
    const deps = makeDeps({
      stopStream: vi.fn().mockRejectedValue(new Error("network error")),
    });

    await runStopMessage(deps);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
  });
});

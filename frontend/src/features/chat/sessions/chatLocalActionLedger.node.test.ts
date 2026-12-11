import { beforeEach, describe, expect, it } from "vitest";
import { buildActionId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { DURABLE_ACTION_KIND } from "@/types/api/contracts.gen";
import {
  clearLocalActionLedgerForSession,
  clearLocalActionOnAcceptedSettlement,
  clearLocalActionOnDefinitiveFailure,
  getLocalActionLedgerEntryForTests,
  hasAnyLocalActionHistoryForSession,
  hasMatchingLocalAction,
  markLocalActionAwaitingSettlement,
  registerLocalAction,
  resetLocalActionLedgerForTests,
} from "./chatLocalActionLedger";

const sessionId = buildSessionId("session-ledger-1");
const otherSessionId = buildSessionId("session-ledger-2");
const actionId = buildActionId("action-ledger-1");
const otherActionId = buildActionId("action-ledger-2");

describe("chat local action ledger", () => {
  beforeEach(() => {
    resetLocalActionLedgerForTests();
  });

  it("has no entries and no history before any admission", () => {
    expect(hasAnyLocalActionHistoryForSession(sessionId)).toBe(false);
    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });

  it("registers an admitted action and matches it by session, action ID, and kind", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(hasAnyLocalActionHistoryForSession(sessionId)).toBe(true);
    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
  });

  it("does not match a different session even with the same action ID", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(hasMatchingLocalAction(otherSessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });

  it("does not match a different action ID in the same session (stale evidence)", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(hasMatchingLocalAction(sessionId, { actionId: otherActionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(
      false,
    );
  });

  it("does not match a different action kind for the same action ID", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.REGENERATE })).toBe(false);
  });

  it("clears the entry on accepted settlement match", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    clearLocalActionOnAcceptedSettlement(sessionId, actionId);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });

  it("does not clear the entry when the settlement's action ID does not match (stale settlement)", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    clearLocalActionOnAcceptedSettlement(sessionId, otherActionId);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
  });

  it("clears the entry on definitive failure", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    clearLocalActionOnDefinitiveFailure(sessionId, actionId);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });

  it("clears the whole session's ledger on departure", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    clearLocalActionLedgerForSession(sessionId);

    expect(hasAnyLocalActionHistoryForSession(sessionId)).toBe(false);
    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });

  it("bounded-cleans the older entry when a newer local action is admitted in the same session", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    registerLocalAction(sessionId, otherActionId, DURABLE_ACTION_KIND.REGENERATE);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
    expect(
      hasMatchingLocalAction(sessionId, { actionId: otherActionId, actionKind: DURABLE_ACTION_KIND.REGENERATE }),
    ).toBe(true);
  });

  it("keeps the entry alive across markLocalActionAwaitingSettlement (Stop path) instead of clearing it", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    markLocalActionAwaitingSettlement(sessionId, actionId);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(true);
    expect(getLocalActionLedgerEntryForTests(sessionId)?.state).toBe("awaiting-settlement");
  });

  it("does not resurrect a cleared entry when markLocalActionAwaitingSettlement targets a stale action ID", () => {
    registerLocalAction(sessionId, actionId, DURABLE_ACTION_KIND.SEND);
    clearLocalActionOnAcceptedSettlement(sessionId, actionId);
    markLocalActionAwaitingSettlement(sessionId, actionId);

    expect(hasMatchingLocalAction(sessionId, { actionId, actionKind: DURABLE_ACTION_KIND.SEND })).toBe(false);
  });
});

import { describe, expect, it } from "vitest";
import type { ApplySettledHistoryOutcome } from "../facade/useChatPageEffects.sessionHistory.presentationGate";
import type { ReconciliationEpisodeState, ReconciliationOutcome } from "./runtimeReconciliationFacade";

describe("ReconciliationEpisodeState vocabulary closure", () => {
  // Independent oracle: every kind either type produces maps to exactly one named episode state
  // (never zero, never more than one), and every state name is reachable from at least one kind.
  // This is a fixture the two owners' types are checked against, not a recomputation of their logic.
  const transportOutcomeKindToEpisodeState: Record<ReconciliationOutcome["kind"], ReconciliationEpisodeState> = {
    settled: "settled-observed",
    "terminal-handoff": "terminal-handoff",
    "duplicate-upgrade-required": "terminal-handoff",
    "owner-cancelled": "idle",
  };

  const applyOutcomeToEpisodeState: Record<ApplySettledHistoryOutcome, ReconciliationEpisodeState> = {
    applied: "applied",
    pending: "pending-presentation",
    "non-effect": "idle",
  };

  const allEpisodeStates: readonly ReconciliationEpisodeState[] = [
    "idle",
    "fetching",
    "settled-observed",
    "applying",
    "pending-presentation",
    "applied",
    "terminal-handoff",
  ];

  it("maps every ReconciliationOutcome.kind to exactly one named episode state", () => {
    const mappedStates = Object.values(transportOutcomeKindToEpisodeState);
    for (const state of mappedStates) {
      expect(allEpisodeStates).toContain(state);
    }
  });

  it("maps every ApplySettledHistoryOutcome to exactly one named episode state", () => {
    const mappedStates = Object.values(applyOutcomeToEpisodeState);
    for (const state of mappedStates) {
      expect(allEpisodeStates).toContain(state);
    }
  });

  it("reaches every named episode state from at least one transport or apply outcome, except the transport-only fetching phase", () => {
    const reachable = new Set([
      ...Object.values(transportOutcomeKindToEpisodeState),
      ...Object.values(applyOutcomeToEpisodeState),
    ]);
    // "fetching" and "applying" have no discrete outcome value of their own: each is an in-flight
    // phase observable only through EpisodeState.inFlight or the call being on the stack.
    const unreachableByDesign: readonly ReconciliationEpisodeState[] = ["fetching", "applying"];
    for (const state of allEpisodeStates) {
      if (unreachableByDesign.includes(state)) continue;
      expect(reachable.has(state)).toBe(true);
    }
  });
});

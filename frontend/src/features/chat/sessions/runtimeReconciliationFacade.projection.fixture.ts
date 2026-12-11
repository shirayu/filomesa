import type { ReconciliationTriggerReason } from "./runtimeReconciliationFacade.contract";

export type RecoveryProjectionTransition = {
  name: string;
  triggerReason?: ReconciliationTriggerReason;
  outcome?: "accepted-applied" | "accepted-pending" | "terminal";
  stall?: true;
  clear?: true;
  expected: { state: "recovering" | null; phase?: "in-progress" | "stalled" };
};

export const recoveryProjectionTransitionFixture: RecoveryProjectionTransition[] = [
  {
    name: "gate-close",
    triggerReason: "event",
    expected: { state: "recovering", phase: "in-progress" },
  },
  {
    name: "accepted-applied-clear",
    outcome: "accepted-applied",
    expected: { state: null },
  },
  {
    name: "accepted-pending-clear-with-apply-precedence",
    outcome: "accepted-pending",
    expected: { state: null },
  },
  {
    name: "terminal-handoff-clear",
    outcome: "terminal",
    expected: { state: null },
  },
  {
    name: "owner-cancellation-stalls",
    stall: true,
    expected: { state: "recovering", phase: "stalled" },
  },
  {
    name: "session-removal-clears",
    clear: true,
    expected: { state: null },
  },
];

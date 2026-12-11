import { afterEach, describe, expect, it, vi } from "vitest";
import { RUNTIME_CONTRACT_VERSION } from "@/types/api/contracts.gen";
import {
  isPersistedMutationGateClosed,
  notifyRuntimeUpgradeRequired,
  registerPersistedMutationGateListener,
  resetRuntimeUpgradeOwnerForTests,
} from "./runtimeReconciliationUpgradeOwner";

afterEach(() => {
  resetRuntimeUpgradeOwnerForTests();
});

describe("runtime reconciliation upgrade owner", () => {
  it("hands off upgrade-required exactly once per runtime version", () => {
    expect(notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION)).toBe(true);
    expect(notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION)).toBe(false);
    expect(notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION)).toBe(false);
  });

  it("closes the persisted mutation gate on the first mismatch and keeps it closed on dedup", () => {
    expect(isPersistedMutationGateClosed()).toBe(false);
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);
    expect(isPersistedMutationGateClosed()).toBe(true);
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);
    expect(isPersistedMutationGateClosed()).toBe(true);
  });

  it("notifies every registered gate listener on each mismatch report, including deduped repeats", () => {
    const listener = vi.fn();
    registerPersistedMutationGateListener(listener);

    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);

    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("stops notifying a listener after it unregisters", () => {
    const listener = vi.fn();
    const unregister = registerPersistedMutationGateListener(listener);
    unregister();

    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);

    expect(listener).not.toHaveBeenCalled();
  });
});

describe("runtime reconciliation upgrade owner mutation coverage", () => {
  it("fails the dedup assertion if a second report for the same version were treated as a fresh handoff", () => {
    // Documents the oracle: notifyRuntimeUpgradeRequired must compare against the
    // last notified version, not just track "has anything ever been notified".
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);
    const secondReport = notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);
    expect(secondReport).toBe(false);
  });
});

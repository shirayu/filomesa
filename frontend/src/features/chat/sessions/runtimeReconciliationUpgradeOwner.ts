import type { RuntimeContractVersion } from "@/types/api/contracts.gen";

/**
 * App-global owner for `upgrade-required` handoffs. Runtime mismatch identity must
 * reach this owner exactly once per runtime version and must close every persisted
 * mutation gate; later mismatches for an already-notified version dedupe silently
 * instead of handing off again.
 */
export type PersistedMutationGateListener = () => void;

let notifiedVersion: RuntimeContractVersion | null = null;
const gateListeners = new Set<PersistedMutationGateListener>();
let gateClosed = false;

export const isPersistedMutationGateClosed = (): boolean => gateClosed;

export const registerPersistedMutationGateListener = (listener: PersistedMutationGateListener): (() => void) => {
  gateListeners.add(listener);
  return () => {
    gateListeners.delete(listener);
  };
};

/**
 * Returns true only the first time a given expected_version is reported, which is
 * exactly when the caller must hand off upgrade-required to its final owner.
 */
export const notifyRuntimeUpgradeRequired = (expectedVersion: RuntimeContractVersion): boolean => {
  gateClosed = true;
  for (const listener of gateListeners) {
    listener();
  }
  if (notifiedVersion === expectedVersion) {
    return false;
  }
  notifiedVersion = expectedVersion;
  return true;
};

export const resetRuntimeUpgradeOwnerForTests = (): void => {
  notifiedVersion = null;
  gateClosed = false;
  gateListeners.clear();
};

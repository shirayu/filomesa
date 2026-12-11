import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import type { SessionId, SessionRevision, SettlementGeneration } from "@/types/semantic-types.gen";

export type LocalCanonicalHistorySyncIdentity = {
  readonly revision: SessionRevision;
  readonly settlementGeneration: SettlementGeneration;
};

const pendingLocalCanonicalHistorySyncs = new Map<SessionId, LocalCanonicalHistorySyncIdentity>();

const identityIsCoveredBy = (
  pending: LocalCanonicalHistorySyncIdentity,
  candidate: LocalCanonicalHistorySyncIdentity,
): boolean => pending.revision === candidate.revision && candidate.settlementGeneration >= pending.settlementGeneration;

export const registerLocalCanonicalHistorySync = (
  sessionId: SessionId,
  runtimeHistory: RuntimeHistorySettledResponse,
): void => {
  pendingLocalCanonicalHistorySyncs.set(sessionId, {
    revision: runtimeHistory.revision,
    settlementGeneration: runtimeHistory.settlement_generation,
  });
};

export const hasLocalCanonicalHistorySync = (
  sessionId: SessionId,
  identity: LocalCanonicalHistorySyncIdentity,
): boolean => {
  const pending = pendingLocalCanonicalHistorySyncs.get(sessionId);
  if (pending === undefined) {
    return false;
  }
  if (identity.revision > pending.revision) {
    pendingLocalCanonicalHistorySyncs.delete(sessionId);
    return false;
  }
  return identityIsCoveredBy(pending, identity);
};

export const consumeLocalCanonicalHistorySync = (
  sessionId: SessionId,
  identity: LocalCanonicalHistorySyncIdentity,
): boolean => {
  if (!hasLocalCanonicalHistorySync(sessionId, identity)) {
    return false;
  }
  const pending = pendingLocalCanonicalHistorySyncs.get(sessionId);
  if (pending && identity.settlementGeneration > pending.settlementGeneration) {
    pendingLocalCanonicalHistorySyncs.delete(sessionId);
  }
  return true;
};

export const resetLocalCanonicalHistorySyncForTest = (): void => {
  if (import.meta.env.MODE !== "test") {
    throw new Error("resetLocalCanonicalHistorySyncForTest is only available in test mode");
  }
  pendingLocalCanonicalHistorySyncs.clear();
};

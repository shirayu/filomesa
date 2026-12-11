import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId, buildSessionRevision } from "@/test/utils/semantic-type-builders";
import { RUNTIME_CONTRACT_VERSION } from "@/types/api/contracts.gen";
import {
  closeSessionMutationGate,
  commitAcceptedApplyRevision,
  commitRevisionFromMutationResult,
  getSessionMutationAvailabilitySnapshot,
  PersistedMutationGateClosedError,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  runPersistedSessionStreamStart,
  SESSION_MUTATION_AVAILABILITY,
  seedSessionRevisionForTest,
  subscribeSessionMutationAvailability,
} from "./chatSaveCoordinator";
import { notifyRuntimeUpgradeRequired, resetRuntimeUpgradeOwnerForTests } from "./runtimeReconciliationUpgradeOwner";

const sessionId = (value: string) => buildSessionId(value);

describe("chatSaveCoordinator persisted mutation gate", () => {
  beforeEach(() => {
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    resetRuntimeUpgradeOwnerForTests();
  });

  it("rejects persisted mutations after an upgrade-required handoff closes the gate", async () => {
    const id = sessionId("session-1");
    seedSessionRevisionForTest(id, 1);
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);

    await expect(runPersistedSessionMutation(id, async (expectedRevision) => expectedRevision)).rejects.toThrow(
      PersistedMutationGateClosedError,
    );
  });

  it("rejects persisted stream starts after an upgrade-required handoff closes the gate", async () => {
    const id = sessionId("session-1");
    seedSessionRevisionForTest(id, 1);
    notifyRuntimeUpgradeRequired(RUNTIME_CONTRACT_VERSION);

    await expect(runPersistedSessionStreamStart(id, async (expectedRevision) => expectedRevision)).rejects.toThrow(
      PersistedMutationGateClosedError,
    );
  });

  it("still allows persisted mutations before any upgrade-required handoff", async () => {
    const id = sessionId("session-1");
    seedSessionRevisionForTest(id, 1);

    await expect(runPersistedSessionMutation(id, async (expectedRevision) => expectedRevision)).resolves.toBe(1);
  });

  it("publishes closed and accepted-apply transitions from the authoritative session gate", () => {
    const id = sessionId("session-availability");
    const listener = vi.fn();
    const unsubscribe = subscribeSessionMutationAvailability(id, listener);

    expect(getSessionMutationAvailabilitySnapshot(id)).toBe(SESSION_MUTATION_AVAILABILITY.AVAILABLE);

    closeSessionMutationGate(id);
    expect(listener).toHaveBeenCalledTimes(1);
    expect(getSessionMutationAvailabilitySnapshot(id)).toBe(SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED);

    commitRevisionFromMutationResult(id, buildSessionRevision(2));
    expect(listener).toHaveBeenCalledTimes(1);
    expect(getSessionMutationAvailabilitySnapshot(id)).toBe(SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED);

    commitAcceptedApplyRevision(id, buildSessionRevision(3));
    expect(listener).toHaveBeenCalledTimes(2);
    expect(getSessionMutationAvailabilitySnapshot(id)).toBe(SESSION_MUTATION_AVAILABILITY.AVAILABLE);

    unsubscribe();
  });
});

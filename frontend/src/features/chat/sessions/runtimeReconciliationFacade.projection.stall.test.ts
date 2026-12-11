import { afterEach, describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { trustedSessionRevision, trustedSettlementGeneration } from "@/types/semantic-types.gen";
import {
  cancelReconciliation,
  clearSessionMutationRecoveryProjection,
  enqueueReconciliationTrigger,
  getSessionMutationRecoverySnapshot,
  resetRuntimeReconciliationFacadeForTests,
  startSessionMutationRecoveryProjection,
  subscribeSessionMutationRecovery,
} from "./runtimeReconciliationFacade";
import { runReconciliationTriggerRequest } from "./runtimeReconciliationFacade.request";
import { acceptingApply, rejectingApply } from "./runtimeReconciliationFacade.test-helpers";

const sessionId = buildSessionId("00000000-0000-4000-8000-000000000201");

const settledPayload = (): RuntimeHistorySettledResponse =>
  createInvalidPayload<RuntimeHistorySettledResponse>({
    status: "settled",
    session_id: sessionId,
    revision: trustedSessionRevision(2),
    settlement_generation: trustedSettlementGeneration(3),
    selection: { kind: "empty" },
    messages: [],
    workflow_history: [],
  });

const deferredFetch = () => {
  const resolvers: Array<() => void> = [];
  const fetch = vi.fn(
    () =>
      new Promise<RuntimeHistorySettledResponse>((resolve) => {
        resolvers.push(() => resolve(settledPayload()));
      }),
  );
  return { fetch, release: (index: number) => resolvers[index]?.() };
};

const phase = () => getSessionMutationRecoverySnapshot(sessionId)?.phase ?? null;
const flush = () => vi.waitFor(() => undefined);

afterEach(() => resetRuntimeReconciliationFacadeForTests());

describe("recovery projection termination paths", () => {
  it("shows stalled when the current generation's apply is rejected as stale", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    expect(phase()).toBe("in-progress");
    const apply = vi.fn(rejectingApply);
    enqueueReconciliationTrigger(sessionId, "event", { apply, fetch: async () => settledPayload() });
    await vi.waitFor(() => expect(phase()).toBe("stalled"));
    expect(apply).toHaveBeenCalledOnce();
  });

  it("shows stalled when the owner cancels the episode", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    const { fetch, release } = deferredFetch();
    enqueueReconciliationTrigger(sessionId, "event", { apply: acceptingApply, fetch });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());
    cancelReconciliation(sessionId);
    expect(phase()).toBe("stalled");
    release(0);
    await flush();
    expect(phase()).toBe("stalled");
  });

  it("stalls a gate-only projection when cancelled before any episode exists", () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    cancelReconciliation(sessionId);
    expect(phase()).toBe("stalled");
  });

  it("restarts in-progress after cancel with the same reason, and ignores the old result afterwards", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    const listener = vi.fn();
    subscribeSessionMutationRecovery(sessionId, listener);
    const { fetch, release } = deferredFetch();
    const apply = vi.fn(acceptingApply);
    enqueueReconciliationTrigger(sessionId, "event", { apply, fetch });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());

    cancelReconciliation(sessionId);
    expect(phase()).toBe("stalled");
    expect(listener).toHaveBeenCalledTimes(1);

    enqueueReconciliationTrigger(sessionId, "event", { apply, fetch });
    expect(phase()).toBe("in-progress");
    expect(listener).toHaveBeenCalledTimes(2);

    release(0);
    await flush();
    expect(phase()).toBe("in-progress");
    expect(apply).not.toHaveBeenCalled();

    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    release(1);
    await vi.waitFor(() => expect(phase()).toBeNull());
    expect(apply).toHaveBeenCalledOnce();
  });

  it("leaves no snapshot when the session is removed while a fetch is in flight", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    const { fetch, release } = deferredFetch();
    enqueueReconciliationTrigger(sessionId, "event", { apply: acceptingApply, fetch });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());
    cancelReconciliation(sessionId);
    clearSessionMutationRecoveryProjection(sessionId);
    expect(phase()).toBeNull();
    release(0);
    await flush();
    expect(phase()).toBeNull();
  });

  it("shows stalled when the last caller lease is cancelled, and in-progress while another caller remains", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    const { fetch, release } = deferredFetch();
    const first = runReconciliationTriggerRequest(sessionId, "event", { apply: acceptingApply, fetch });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());
    const second = runReconciliationTriggerRequest(sessionId, "event", { apply: acceptingApply, fetch });

    first.cancel();
    expect(phase()).toBe("in-progress");
    second.cancel();
    expect(phase()).toBe("stalled");

    const listener = vi.fn();
    subscribeSessionMutationRecovery(sessionId, listener);
    release(0);
    await flush();
    expect(phase()).toBe("stalled");
    expect(listener).not.toHaveBeenCalled();
  });

  it("restarts in-progress after the last lease is cancelled and the same reason is requested again", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    const { fetch, release } = deferredFetch();
    const only = runReconciliationTriggerRequest(sessionId, "event", { apply: acceptingApply, fetch });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());
    only.cancel();
    expect(phase()).toBe("stalled");

    runReconciliationTriggerRequest(sessionId, "event", { apply: acceptingApply, fetch });
    expect(phase()).toBe("in-progress");
    release(0);
    await flush();
    expect(phase()).toBe("in-progress");
  });

  it("keeps in-progress when a stale ack is followed by a deferred request that is already running", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    const seen: Array<string | null> = [];
    subscribeSessionMutationRecovery(sessionId, () => seen.push(phase()));
    let resolveApply: () => void = () => undefined;
    const applyA = vi.fn(
      (_payload: unknown, context: Parameters<typeof rejectingApply>[1]) =>
        new Promise<ReturnType<typeof rejectingApply>>((resolve) => {
          resolveApply = () => resolve(rejectingApply(_payload, context));
        }),
    );
    const { fetch, release } = deferredFetch();
    enqueueReconciliationTrigger(sessionId, "event", { apply: applyA, fetch });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());
    release(0);
    await vi.waitFor(() => expect(applyA).toHaveBeenCalledOnce());

    enqueueReconciliationTrigger(sessionId, "event", { apply: acceptingApply, fetch });
    resolveApply();
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
    expect(phase()).toBe("in-progress");
    expect(seen).not.toContain("stalled");
    release(1);
    await vi.waitFor(() => expect(phase()).toBeNull());
  });
});

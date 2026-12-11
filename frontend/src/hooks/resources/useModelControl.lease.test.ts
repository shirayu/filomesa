import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiSdk from "@/types/api/sdk.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { MODEL_LEASE_OPERATION_CONTRACT } from "./__tests__/modelLeaseOperationContract.fixture";
import { MODEL_LEASE_TERMINAL_OUTCOMES } from "./__tests__/modelLeaseTerminalOutcome.fixture";
import { ModelControlProvider, useModelControl } from "./useModelControl";

const uuidMock = vi.hoisted(() => ({
  counter: 0,
  ownerId: "11111111-1111-4111-8111-111111111111",
  commandId: "55555555-5555-4555-8555-555555555555",
  reacquireCommandId: "66666666-6666-4666-8666-666666666666",
}));
const crossTabEventMock = vi.hoisted(() => ({
  handlers: new Map<string, Set<(event?: unknown) => void>>(),
}));
const ownerId = uuidMock.ownerId;
const secondOwnerId = "22222222-2222-4222-8222-222222222222";
const leaseId = "33333333-3333-4333-8333-333333333333";
const secondLeaseId = "44444444-4444-4444-8444-444444444444";
const modelId = trustedWireModelId("test-model");
const otherModelId = trustedWireModelId("other-model");
const wrapper = ({ children }: { children: ReactNode }) => createElement(ModelControlProvider, null, children);
const apiResult = <T>(data: T) => ({
  data,
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});
const lease = (
  id: string,
  owner: string,
  expiresAt = "2026-08-04T00:00:00Z",
  forModelId = modelId,
  controlRevision = 0,
) => ({
  lease_id: id,
  model_id: forModelId,
  owner_id: owner,
  // lint: stable-time-exempt - lease projection fixture uses a fixed API-shaped timestamp independent of clock behavior
  expires_at: expiresAt,
  control_revision: controlRevision,
});
const listResult = (leases: ReturnType<typeof lease>[]) => apiResult({ leases, controls: [] });
type LeaseApiResult = ReturnType<typeof apiResult<ReturnType<typeof lease>>>;
const deferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
};

vi.mock("@/types/api/sdk.gen", () => ({
  acquireModelLeaseApiModelsLeasesPost: vi.fn(),
  listModelLeasesApiModelsLeasesGet: vi.fn(),
  loadModelApiModelsLoadPost: vi.fn(),
  releaseModelLeaseApiModelsLeasesLeaseIdDelete: vi.fn(),
  renewModelLeaseApiModelsLeasesLeaseIdPatch: vi.fn(),
  unloadModelApiModelsUnloadPost: vi.fn(),
}));
vi.mock("@/lib/api-client", () => ({ apiClient: {} }));
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: vi.fn((type: string, handler: (event?: unknown) => void) => {
      const handlers = crossTabEventMock.handlers.get(type) ?? new Set();
      handlers.add(handler);
      crossTabEventMock.handlers.set(type, handlers);
      return () => crossTabEventMock.handlers.get(type)?.delete(handler);
    }),
    publish: vi.fn(),
  },
}));
vi.mock("@/services/crossTabEvents", () => ({
  CROSS_TAB_EVENT_TYPE: { AUTH_LOGOUT: "auth.logout", MODEL_LEASES_CHANGED: "model.leases.changed" },
}));
function translate(key: string, params?: Record<string, string>) {
  return params?.model ? `${key}:${params.model}` : key;
}
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: translate }) }));
const handleError = vi.fn();
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleSuccess: vi.fn(), handleError }),
}));
vi.mock("uuid", async (importOriginal) => {
  const actual = await importOriginal<typeof import("uuid")>();
  return {
    ...actual,
    v4: vi.fn(() => {
      const value =
        uuidMock.counter === 0
          ? uuidMock.ownerId
          : uuidMock.counter === 1
            ? uuidMock.commandId
            : uuidMock.reacquireCommandId;
      uuidMock.counter += 1;
      return value;
    }),
  };
});
const emitModelLeasesChanged = (changedModelId: string) => {
  for (const handler of crossTabEventMock.handlers.get("model.leases.changed") ?? []) {
    handler({ payload: { modelId: changedModelId } });
  }
};

describe("useModelControl lease projection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    uuidMock.counter = 0;
    crossTabEventMock.handlers.clear();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
    vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockResolvedValue(apiResult({ released: true }));
    vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
  });

  it("projects active backend leases after the initial generated-client read", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    const { result } = renderHook(() => useModelControl(), { wrapper });

    act(() => result.current.syncWithRunningModels(new Set([modelId])));

    await waitFor(() => expect(result.current.getModelState(modelId)).toMatchObject({ isOn: true, isLocked: true }));
    expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledWith({ client: {} });
  });

  it("acquires an owner-scoped lease through the generated command client", async () => {
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled());

    await act(async () => result.current.acquireModelLease(modelId));

    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledWith({
      client: {},
      body: {
        model_id: modelId,
        owner_id: ownerId,
        command_id: uuidMock.commandId,
      },
    });
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));
  });

  it("runs a model operation under a new lease and releases only that lease afterward", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(
      listResult([lease(secondLeaseId, secondOwnerId)]),
    );
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));
    const operation = vi.fn(async () => "generated");

    await expect(result.current.runWithModelLease(modelId, operation)).resolves.toBe("generated");

    expect(operation).toHaveBeenCalledOnce();
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledWith({
      client: {},
      body: { model_id: modelId, owner_id: ownerId, command_id: uuidMock.commandId },
    });
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledWith({
      client: {},
      path: { lease_id: leaseId },
      query: { model_id: modelId, owner_id: ownerId },
    });
    expect(apiSdk.unloadModelApiModelsUnloadPost).not.toHaveBeenCalled();
  });

  it.each(MODEL_LEASE_TERMINAL_OUTCOMES)(
    "releases the operation lease after the $terminal terminal outcome",
    async ({ execution, result: outcome }) => {
      const { result } = renderHook(() => useModelControl(), { wrapper });
      act(() => result.current.syncWithRunningModels(new Set([modelId])));
      await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));

      const operation = result.current.runWithModelLease(modelId, async () => {
        if (execution === "reject") throw outcome;
        return outcome;
      });
      if (execution === "reject") {
        await expect(operation).rejects.toBe(outcome);
      } else {
        await expect(operation).resolves.toEqual(outcome);
      }

      expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledOnce();
      await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(false));
    },
  );

  it("shares one lease across overlapping operations and releases it after the last operation", async () => {
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));
    const first = deferred<void>();
    const second = deferred<void>();
    const operationA = result.current.runWithModelLease(modelId, () => first.promise);
    const operationB = result.current.runWithModelLease(modelId, () => second.promise);
    await waitFor(() => expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(1));
    await waitFor(() =>
      expect(result.current.getModelState(modelId).isLocked).toBe(
        MODEL_LEASE_OPERATION_CONTRACT.operationStarted.protected,
      ),
    );

    first.resolve();
    await operationA;
    expect(result.current.getModelState(modelId).isLocked).toBe(
      MODEL_LEASE_OPERATION_CONTRACT.oneOfTwoOperationsEnded.protected,
    );
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(
      MODEL_LEASE_OPERATION_CONTRACT.oneOfTwoOperationsEnded.releaseCalls,
    );

    second.resolve();
    await operationB;
    await waitFor(() =>
      expect(result.current.getModelState(modelId).isLocked).toBe(
        MODEL_LEASE_OPERATION_CONTRACT.allOperationsEnded.protected,
      ),
    );
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(
      MODEL_LEASE_OPERATION_CONTRACT.allOperationsEnded.releaseCalls,
    );
  });

  it("keeps the user lock after an operation that overlaps it", async () => {
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));
    const gate = deferred<void>();
    const operation = result.current.runWithModelLease(modelId, () => gate.promise);
    await waitFor(() => expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(1));
    await act(async () => result.current.acquireModelLease(modelId));

    gate.resolve();
    await operation;

    expect(result.current.getModelState(modelId).isLocked).toBe(
      MODEL_LEASE_OPERATION_CONTRACT.userLockOutlivesOperation.protected,
    );
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(
      MODEL_LEASE_OPERATION_CONTRACT.userLockOutlivesOperation.releaseCalls,
    );
  });

  it("lets a new operation acquire protection after explicit unlock", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    const releaseGate = deferred<ReturnType<typeof apiResult<{ released: boolean }>>>();
    vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockReturnValueOnce(releaseGate.promise);
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));

    const unlock = result.current.releaseCurrentTabModelLease(modelId);
    await waitFor(() => expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(1));
    const nextOperation = result.current.runWithModelLease(modelId, async () => "new generation");
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).not.toHaveBeenCalled();

    releaseGate.resolve(apiResult({ released: true }));
    await unlock;
    await expect(nextOperation).resolves.toBe("new generation");
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(
      MODEL_LEASE_OPERATION_CONTRACT.operationAfterExplicitUnlock.acquireCalls,
    );
  });

  it("does not reacquire protection when an operation suppressed by explicit unlock later settles", async () => {
    const operationGate = deferred<void>();
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await act(async () => result.current.acquireModelLease(modelId));
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));
    const acquisitionsBeforeOperation = vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mock.calls.length;

    const operation = result.current.runWithModelLease(modelId, () => operationGate.promise);
    const release = result.current.releaseCurrentTabModelLease(modelId);
    await act(async () => release);
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(false));

    await act(async () => {
      operationGate.resolve();
      await operation;
    });

    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(
      acquisitionsBeforeOperation + MODEL_LEASE_OPERATION_CONTRACT.suppressedOperationAfterUnlock.acquireCalls,
    );
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(
      MODEL_LEASE_OPERATION_CONTRACT.suppressedOperationAfterUnlock.releaseCalls,
    );
    await waitFor(() =>
      expect(result.current.getModelState(modelId).isLocked).toBe(
        MODEL_LEASE_OPERATION_CONTRACT.suppressedOperationAfterUnlock.protected,
      ),
    );
  });

  it("releases a lease acquired after its operation was explicitly suppressed", async () => {
    const pendingAcquire = deferred<LeaseApiResult>();
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockReturnValueOnce(pendingAcquire.promise);
    const operation = vi.fn(async () => "continues without protection");
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));

    const running = result.current.runWithModelLease(modelId, operation);
    await waitFor(() => expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledOnce());
    await act(async () => result.current.releaseCurrentTabModelLease(modelId));

    await act(async () => {
      pendingAcquire.resolve(apiResult(lease(leaseId, ownerId)));
      await pendingAcquire.promise;
      await running;
    });

    expect(operation).toHaveBeenCalledOnce();
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledOnce();
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(
      MODEL_LEASE_OPERATION_CONTRACT.leaseAcquiredAfterSuppression.releaseCalls,
    );
    await waitFor(() =>
      expect(result.current.getModelState(modelId).isLocked).toBe(
        MODEL_LEASE_OPERATION_CONTRACT.leaseAcquiredAfterSuppression.protected,
      ),
    );
  });

  it("keeps an existing current-tab lease after an operation", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));

    await result.current.runWithModelLease(modelId, async () => undefined);

    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).not.toHaveBeenCalled();
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).not.toHaveBeenCalled();
  });

  it("does not acquire a lease for a stopped model", async () => {
    const { result } = renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled());

    await act(async () => result.current.acquireModelLease(modelId));

    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).not.toHaveBeenCalled();
    expect(result.current.getModelState(modelId)).toMatchObject({ isOn: false, isLocked: false });
  });

  // Regression: acquire is gated only by an explicit model id and the running (`isOn`) control
  // state, never by whether that id appears in a `/api/models` catalog -- this module has no
  // import of the model catalog/availability hook at all, so a model catalog error, empty
  // response, or partial-failure state cannot suppress an acquire for a model the caller
  // explicitly names and has already marked running.
  it("acquires a lease for an explicit model id and isOn state with no model-catalog membership check", async () => {
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockResolvedValue(
      apiResult(lease(leaseId, ownerId, undefined, otherModelId)),
    );
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([otherModelId])));
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled());

    await act(async () => result.current.acquireModelLease(otherModelId));

    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledWith({
      client: {},
      body: {
        model_id: otherModelId,
        owner_id: ownerId,
        command_id: uuidMock.commandId,
      },
    });
    await waitFor(() => expect(result.current.getModelState(otherModelId).isLocked).toBe(true));
  });

  it("releases only the current owner lease and keeps another owner projected", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(
      listResult([lease(leaseId, ownerId), lease(secondLeaseId, secondOwnerId)]),
    );
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));

    await act(async () => result.current.releaseCurrentTabModelLease(modelId));

    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledWith({
      client: {},
      path: { lease_id: leaseId },
      query: { model_id: modelId, owner_id: ownerId },
    });
    await waitFor(() =>
      expect(result.current.getModelState(modelId).isLocked).toBe(
        MODEL_LEASE_OPERATION_CONTRACT.otherTabLease.isLocked,
      ),
    );
  });

  it("releases a current-owner lease even when the running projection is stopped", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));

    await act(async () => result.current.releaseCurrentTabModelLease(modelId));

    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledWith({
      client: {},
      path: { lease_id: leaseId },
      query: { model_id: modelId, owner_id: ownerId },
    });
  });

  it("refreshes only the changed model after a model lease cross-tab event", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));

    emitModelLeasesChanged(modelId);

    await waitFor(() =>
      expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenLastCalledWith({
        client: {},
        query: { model_id: modelId },
      }),
    );
  });

  it("does not apply a renew response that started before current-tab release", async () => {
    vi.useFakeTimers();
    try {
      const pendingRenew = deferred<LeaseApiResult>();
      vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
      vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mockReturnValueOnce(pendingRenew.promise);
      const { result } = renderHook(() => useModelControl(), { wrapper });

      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(result.current.getModelState(modelId).isLocked).toBe(true);
      await act(async () => {
        await vi.advanceTimersByTimeAsync(15_000);
      });
      expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).toHaveBeenCalledTimes(1);

      await act(async () => result.current.releaseCurrentTabModelLease(modelId));
      await act(async () => {
        pendingRenew.resolve(apiResult(lease(leaseId, ownerId)));
        await pendingRenew.promise;
      });

      expect(result.current.getModelState(modelId).isLocked).toBe(false);
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not create more than one app-global renewal timer per mount", () => {
    const setIntervalSpy = vi.spyOn(globalThis, "setInterval");
    renderHook(() => useModelControl(), { wrapper });
    expect(setIntervalSpy).toHaveBeenCalledTimes(1);
    expect(setIntervalSpy).toHaveBeenCalledWith(expect.any(Function), 15_000);
    setIntervalSpy.mockRestore();
  });

  describe("unload guard projection", () => {
    it("surfaces blocked_by_active_lease as a distinct error instead of a generic unload failure", async () => {
      vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
      vi.mocked(apiSdk.unloadModelApiModelsUnloadPost).mockResolvedValue(
        apiResult({ success: false, model_id: modelId, blocked_by_active_lease: true }),
      );
      const { result } = renderHook(() => useModelControl(), { wrapper });
      act(() => result.current.syncWithRunningModels(new Set([modelId])));
      await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));

      await act(async () => result.current.toggleModelPower(modelId));

      expect(handleError).toHaveBeenCalledWith(expect.any(Error), "chat.models.unloadBlockedByActiveLease:test-model");
    });
  });
});

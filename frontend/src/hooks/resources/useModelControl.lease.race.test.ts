import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import * as apiSdk from "@/types/api/sdk.gen";
import type { ListModelLeasesResponse } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { ModelControlProvider, useModelControl } from "./useModelControl";

const uuidMock = vi.hoisted(() => ({ counter: 0, ownerId: "11111111-1111-4111-8111-111111111111" }));
const crossTabEventMock = vi.hoisted(() => ({ handlers: new Map<string, Set<(event?: unknown) => void>>() }));
const ownerId = uuidMock.ownerId;
const secondOwnerId = "22222222-2222-4222-8222-222222222222";
const leaseId = "33333333-3333-4333-8333-333333333333";
const secondLeaseId = "44444444-4444-4444-8444-444444444444";
const modelId = trustedWireModelId("test-model");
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
const listResult = (leases: ReturnType<typeof lease>[], controlRevision?: number) =>
  apiResult<ListModelLeasesResponse>({
    leases,
    controls: controlRevision === undefined ? [] : [{ model_id: modelId, control_revision: controlRevision }],
  });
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
function translate(key: string) {
  return key;
}
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: translate }) }));
const handleError = vi.hoisted(() => vi.fn());
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleSuccess: vi.fn(), handleError }),
}));
vi.mock("uuid", async (importOriginal) => ({
  ...(await importOriginal<typeof import("uuid")>()),
  v4: vi.fn(() => uuidMock.ownerId),
}));
const emitModelLeasesChanged = (changedModelId: string) => {
  for (const handler of crossTabEventMock.handlers.get("model.leases.changed") ?? []) {
    handler({ payload: { modelId: changedModelId } });
  }
};

type ListResult = ReturnType<typeof apiResult<ListModelLeasesResponse>>;
type LeaseResult = ReturnType<typeof apiResult<ReturnType<typeof lease>>>;

describe("useModelControl lease race barriers", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    uuidMock.counter = 0;
    crossTabEventMock.handlers.clear();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
    vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockResolvedValue(apiResult({ released: true }));
    vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
  });

  it("keeps a newer lease projection when an older list response resolves later", async () => {
    const olderResponse = deferred<ListResult>();
    const newerResponse = deferred<ListResult>();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet)
      .mockResolvedValueOnce(listResult([]))
      .mockReturnValueOnce(olderResponse.promise)
      .mockReturnValueOnce(newerResponse.promise);
    const { result } = renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled());

    emitModelLeasesChanged(modelId);
    emitModelLeasesChanged(modelId);
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(3));

    await act(async () => {
      newerResponse.resolve(listResult([lease(secondLeaseId, secondOwnerId, undefined, modelId, 2)], 2));
      await newerResponse.promise;
    });
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));

    await act(async () => {
      olderResponse.resolve(listResult([], 1));
      await olderResponse.promise;
    });

    expect(result.current.getModelState(modelId).isLocked).toBe(true);
  });

  it("does not publish or project an acquire response invalidated by a newer release", async () => {
    const pendingAcquire = deferred<LeaseResult>();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockReturnValueOnce(pendingAcquire.promise);
    const { result } = renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));

    void result.current.acquireModelLease(modelId);
    await waitFor(() => expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(1));
    act(() => {
      void result.current.releaseCurrentTabModelLease(modelId);
    });
    await waitFor(() => expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(1));
    expect(vi.mocked(crossTabEventService.publish)).toHaveBeenCalledTimes(1);

    act(() => {
      pendingAcquire.resolve(apiResult(lease(leaseId, ownerId)));
    });
    await pendingAcquire.promise;

    expect(vi.mocked(crossTabEventService.publish)).toHaveBeenCalledTimes(1);
  });

  it("silently reconciles a recovery control-revision conflict", async () => {
    const conflict = {
      status: 409,
      detail: "stale control revision",
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: SERVER_ERROR_CODE.MODEL_LEASE_CONTROL_REVISION_CONFLICT,
      category: "server",
      workflow_error_policy: null,
    };
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockImplementation((options) =>
      Promise.resolve(options?.query ? listResult([], 1) : listResult([], 0)),
    );
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost)
      .mockResolvedValueOnce(apiResult(lease(leaseId, ownerId)))
      .mockRejectedValueOnce(conflict);
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled());

    await act(async () => result.current.acquireModelLease(modelId));
    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    await waitFor(() => expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(2));
    expect(handleError).not.toHaveBeenCalled();
    expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledWith({
      client: {},
      query: { model_id: modelId },
    });
    expect(result.current.getModelState(modelId).isLocked).toBe(false);
  });

  it("keeps the explicit acquire failure notification", async () => {
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockRejectedValueOnce(new Error("provider unavailable"));
    const { result, unmount } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled());

    await act(async () => result.current.acquireModelLease(modelId));

    expect(handleError).toHaveBeenCalledWith(expect.any(Error), "chat.models.lockError");
    unmount();
  });
});

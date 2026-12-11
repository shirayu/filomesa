import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode, StrictMode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiSdk from "@/types/api/sdk.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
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
const strictWrapper = ({ children }: { children: ReactNode }) =>
  createElement(StrictMode, null, createElement(ModelControlProvider, null, children));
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

vi.mock("@/types/api/sdk.gen", () => ({
  acquireModelLeaseApiModelsLeasesPost: vi.fn(),
  listModelLeasesApiModelsLeasesGet: vi.fn(),
  listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet: vi.fn(),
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
const emitAuthLogout = () => {
  for (const handler of crossTabEventMock.handlers.get("auth.logout") ?? []) handler();
};

describe("useModelControl lease projection app-global lifecycle: renewal, reacquire, and best-effort release", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    uuidMock.counter = 0;
    crossTabEventMock.handlers.clear();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).mockResolvedValue(
      apiResult({ failures: [] }),
    );
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
    vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockResolvedValue(apiResult({ released: true }));
    vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
  });

  it("loads lease and provider failure projections once under StrictMode effect replay", async () => {
    renderHook(() => useModelControl(), { wrapper: strictWrapper });

    await waitFor(() => {
      expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1);
      expect(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).toHaveBeenCalledTimes(1);
    });
  });

  it("renews every owner-held lease on the 15s interval without a feature hook re-acquiring", async () => {
    vi.useFakeTimers();
    try {
      vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(
        listResult([lease(leaseId, ownerId, "2026-08-04T00:00:00Z", modelId)]),
      );
      renderHook(() => useModelControl(), { wrapper });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(15_000);
      });

      expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).toHaveBeenCalledWith({
        client: {},
        path: { lease_id: leaseId },
        query: { model_id: modelId, owner_id: ownerId },
      });
      expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("renews every owner-held lease across multiple models on the same tick", async () => {
    vi.useFakeTimers();
    try {
      vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(
        listResult([
          lease(leaseId, ownerId, "2026-08-04T00:00:00Z", modelId),
          lease(secondLeaseId, ownerId, "2026-08-04T00:00:00Z", otherModelId),
        ]),
      );
      renderHook(() => useModelControl(), { wrapper });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(15_000);
      });

      expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not renew another owner's lease", async () => {
    vi.useFakeTimers();
    try {
      vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(
        listResult([lease(secondLeaseId, secondOwnerId)]),
      );
      renderHook(() => useModelControl(), { wrapper });
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0);
      });
      expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled();

      await act(async () => {
        await vi.advanceTimersByTimeAsync(15_000);
      });

      expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("stops the renewal timer on unmount instead of leaking it across route changes", () => {
    vi.useFakeTimers();
    try {
      const { unmount } = renderHook(() => useModelControl(), { wrapper });
      unmount();

      const renewCallsBeforeTick = vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mock.calls.length;
      vi.advanceTimersByTime(30_000);
      expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).toHaveBeenCalledTimes(renewCallsBeforeTick);
    } finally {
      vi.useRealTimers();
    }
  });

  it("reconciles the lease projection from the backend when visibility returns", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));

    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(2));
  });

  it("does not reconcile from the backend while the tab stays hidden", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));

    Object.defineProperty(document, "visibilityState", { value: "hidden", configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1);
  });

  it("reconciles the lease projection when the window regains focus", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));

    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => {
      window.dispatchEvent(new Event("focus"));
    });

    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(2));
  });

  it("renews an active owned lease before completing focus reconciliation", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));

    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    await waitFor(() => expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).toHaveBeenCalledTimes(1));
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).not.toHaveBeenCalled();
  });

  it("reacquires an expired owned lease with a new command when visibility returns", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));

    await act(async () => result.current.acquireModelLease(modelId));
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(1);

    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    await waitFor(() => expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(2));
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenLastCalledWith({
      client: {},
      body: {
        model_id: modelId,
        owner_id: ownerId,
        command_id: uuidMock.reacquireCommandId,
        expected_control_revision: 0,
      },
    });
  });

  it("does not reacquire an explicitly released model when visibility returns", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(1));

    await act(async () => result.current.acquireModelLease(modelId));
    await act(async () => result.current.releaseCurrentTabModelLease(modelId));
    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(1);
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(1);

    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalledTimes(2));

    expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).toHaveBeenCalledTimes(1);
  });

  it("releases only this owner's leases on a cross-tab logout event", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(
      listResult([lease(leaseId, ownerId), lease(secondLeaseId, secondOwnerId)]),
    );
    const { result } = renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));

    await act(async () => {
      emitAuthLogout();
    });

    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledTimes(1);
    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalledWith({
      client: {},
      path: { lease_id: leaseId },
      query: { model_id: modelId, owner_id: ownerId },
    });
  });

  it("releases owned leases best-effort on pagehide without throwing on failure", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockRejectedValue(new Error("network lost"));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    // Wait for the lease list response to actually land in state (not just for the
    // API call to have started) before dispatching pagehide, otherwise the handler's
    // leasesRef snapshot can still be empty under contended scheduling and the
    // release call never fires.
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));

    expect(() => {
      window.dispatchEvent(new Event("pagehide"));
    }).not.toThrow();

    await waitFor(() => expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).toHaveBeenCalled());
  });

  it("stops reacting to logout and pagehide after unmount", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
    const { unmount } = renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenCalled());
    unmount();

    emitAuthLogout();
    window.dispatchEvent(new Event("pagehide"));

    expect(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).not.toHaveBeenCalled();
  });
});

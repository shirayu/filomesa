import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiSdk from "@/types/api/sdk.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { ModelControlProvider, useModelControl } from "./useModelControl";

const uuidMock = vi.hoisted(() => ({ ownerId: "11111111-1111-4111-8111-111111111111" }));
const crossTabEventMock = vi.hoisted(() => ({ handlers: new Map<string, Set<() => void>>() }));
const ownerId = uuidMock.ownerId;
const leaseId = "33333333-3333-4333-8333-333333333333";
const modelId = trustedWireModelId("test-model");
const wrapper = ({ children }: { children: ReactNode }) => createElement(ModelControlProvider, null, children);

const apiResult = <T>(data: T) => ({
  data,
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});

const lease = (id: string, owner: string) => ({
  lease_id: id,
  model_id: modelId,
  owner_id: owner,
  // lint: stable-time-exempt - lease projection fixture uses a fixed API-shaped timestamp independent of clock behavior
  expires_at: "2026-08-04T00:00:00Z",
  control_revision: 0,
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
vi.mock("@/services/crossTabEvents", () => ({
  CROSS_TAB_EVENT_TYPE: { AUTH_LOGOUT: "auth.logout", MODEL_LEASES_CHANGED: "model.leases.changed" },
}));
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: vi.fn((type: string, handler: () => void) => {
      const handlers = crossTabEventMock.handlers.get(type) ?? new Set();
      handlers.add(handler);
      crossTabEventMock.handlers.set(type, handlers);
      return () => crossTabEventMock.handlers.get(type)?.delete(handler);
    }),
    publish: vi.fn(),
  },
}));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
const handleError = vi.fn();
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleSuccess: vi.fn(), handleError }),
}));
vi.mock("uuid", () => ({ v4: vi.fn(() => uuidMock.ownerId) }));

const emitAuthLogout = () => {
  for (const handler of crossTabEventMock.handlers.get("auth.logout") ?? []) handler();
};
const setVisible = () => Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });

describe("useModelControl lease failure transitions", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    crossTabEventMock.handlers.clear();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([]));
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).mockResolvedValue(
      apiResult({ failures: [] }),
    );
    vi.mocked(apiSdk.acquireModelLeaseApiModelsLeasesPost).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
    vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockResolvedValue(apiResult({ released: true }));
    vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mockResolvedValue(apiResult(lease(leaseId, ownerId)));
  });

  it("does not renew or reacquire after an explicit release fails", async () => {
    vi.useFakeTimers();
    try {
      vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet)
        .mockResolvedValueOnce(listResult([lease(leaseId, ownerId)]))
        .mockResolvedValue(listResult([]));
      vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockRejectedValue(new Error("network lost"));
      const { result, unmount } = renderHook(() => useModelControl(), { wrapper });
      act(() => vi.advanceTimersByTime(0));
      await result.current.releaseCurrentTabModelLease(modelId);
      vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mockClear();
      act(() => vi.advanceTimersByTime(15_000));
      expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).not.toHaveBeenCalled();
      setVisible();
      act(() => document.dispatchEvent(new Event("visibilitychange")));
      act(() => vi.advanceTimersByTime(0));
      expect(apiSdk.acquireModelLeaseApiModelsLeasesPost).not.toHaveBeenCalled();
      unmount();
    } finally {
      vi.useRealTimers();
    }
  });

  it.each(["logout", "pagehide"] as const)("does not renew after a failed %s release while mounted", async (event) => {
    vi.useFakeTimers();
    try {
      vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(leaseId, ownerId)]));
      vi.mocked(apiSdk.releaseModelLeaseApiModelsLeasesLeaseIdDelete).mockRejectedValue(new Error("network lost"));
      const { unmount } = renderHook(() => useModelControl(), { wrapper });
      act(() => vi.advanceTimersByTime(0));
      vi.mocked(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).mockClear();
      event === "logout" ? emitAuthLogout() : window.dispatchEvent(new Event("pagehide"));
      act(() => vi.advanceTimersByTime(15_000));
      expect(apiSdk.renewModelLeaseApiModelsLeasesLeaseIdPatch).not.toHaveBeenCalled();
      unmount();
    } finally {
      vi.useRealTimers();
    }
  });

  it("preserves the running projection when unload is blocked by an active lease", async () => {
    vi.mocked(apiSdk.unloadModelApiModelsUnloadPost).mockResolvedValue(
      apiResult({ success: false, model_id: modelId, blocked_by_active_lease: true }),
    );
    const { result, unmount } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));
    await result.current.toggleModelPower(modelId);
    expect(handleError).toHaveBeenCalledWith(expect.any(Error), "chat.models.unloadBlockedByActiveLease");
    expect(result.current.getModelState(modelId).isOn).toBe(true);
    unmount();
  });

  it("preserves the running projection when unload fails", async () => {
    vi.mocked(apiSdk.unloadModelApiModelsUnloadPost).mockRejectedValue(new Error("provider unavailable"));
    const { result, unmount } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isOn).toBe(true));
    await result.current.toggleModelPower(modelId);
    expect(result.current.getModelState(modelId).isOn).toBe(true);
    unmount();
  });
});

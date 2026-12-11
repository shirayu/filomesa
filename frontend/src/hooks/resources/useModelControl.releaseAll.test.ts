import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiSdk from "@/types/api/sdk.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { ModelControlProvider, useModelControl } from "./useModelControl";

const ownerId = "11111111-1111-4111-8111-111111111111";
const leaseId = "33333333-3333-4333-8333-333333333333";
const modelId = trustedWireModelId("test-model");
const wrapper = ({ children }: { children: ReactNode }) => createElement(ModelControlProvider, null, children);

const apiResult = <T>(data: T) => ({
  data,
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});
const lease = (controlRevision: number) => ({
  lease_id: leaseId,
  model_id: modelId,
  owner_id: ownerId,
  // lint: stable-time-exempt - lease projection fixture uses a fixed API-shaped timestamp independent of clock behavior
  expires_at: "2026-08-04T00:00:00Z",
  control_revision: controlRevision,
});
const listResult = (leases: ReturnType<typeof lease>[], controlRevision: number) =>
  apiResult({ leases, controls: [{ model_id: modelId, control_revision: controlRevision }] });

vi.mock("@/types/api/sdk.gen", () => ({
  listModelLeasesApiModelsLeasesGet: vi.fn(),
  listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet: vi.fn(),
  releaseAllModelLeasesApiModelsLeasesDelete: vi.fn(),
  renewModelLeaseApiModelsLeasesLeaseIdPatch: vi.fn(),
}));
vi.mock("@/lib/api-client", () => ({ apiClient: {} }));
vi.mock("@/services/crossTabEvents", () => ({
  CROSS_TAB_EVENT_TYPE: { AUTH_LOGOUT: "auth.logout", MODEL_LEASES_CHANGED: "model.leases.changed" },
}));
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { subscribe: vi.fn(() => vi.fn()), publish: vi.fn() },
}));
const translate = vi.hoisted(() => vi.fn((key: string) => key));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: translate }),
}));
const handleError = vi.hoisted(() => vi.fn());
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleSuccess: vi.fn(), handleError }),
}));
vi.mock("uuid", () => ({ v4: vi.fn(() => ownerId) }));

describe("useModelControl release-all readback", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([], 0));
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).mockResolvedValue(
      apiResult({ failures: [] }),
    );
    vi.mocked(apiSdk.releaseAllModelLeasesApiModelsLeasesDelete).mockResolvedValue(
      apiResult({ model_id: modelId, released_count: 1, control_revision: 1 }),
    );
  });

  it("keeps the lease projected when canonical readback fails", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(0)], 0));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockRejectedValueOnce(new Error("readback unavailable"));

    await act(async () => expect(await result.current.releaseAllModelLeases(modelId)).toBe("failed"));

    expect(result.current.getModelState(modelId).isLocked).toBe(true);
    expect(apiSdk.releaseAllModelLeasesApiModelsLeasesDelete).toHaveBeenCalledWith({
      client: {},
      body: { model_id: modelId, expected_control_revision: 0 },
    });
  });

  it("publishes release-all only after canonical readback confirms the model is clear", async () => {
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult([lease(0)], 0));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    act(() => result.current.syncWithRunningModels(new Set([modelId])));
    await waitFor(() => expect(result.current.getModelState(modelId).isLocked).toBe(true));
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValueOnce(listResult([], 1));

    await act(async () => expect(await result.current.releaseAllModelLeases(modelId)).toBe("released"));

    expect(result.current.getModelState(modelId).isLocked).toBe(false);
    expect(apiSdk.listModelLeasesApiModelsLeasesGet).toHaveBeenLastCalledWith({
      client: {},
      query: { model_id: modelId },
    });
  });
});

import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiSdk from "@/types/api/sdk.gen";
import type { ModelLeaseProviderFailureState } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { ModelControlProvider, useModelControl } from "./useModelControl";

const modelId = trustedWireModelId("test-model");
const wrapper = ({ children }: { children: ReactNode }) => createElement(ModelControlProvider, null, children);

const apiResult = <T>(data: T) => ({
  data,
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});

const listResult = (leases: never[] = []) => apiResult({ leases, controls: [] });

const failure = (state: ModelLeaseProviderFailureState) => ({
  model_id: modelId,
  state,
  // lint: stable-time-exempt - provider-failure projection fixture uses a fixed API-shaped timestamp independent of clock behavior
  updated_at: "2026-08-04T00:00:00Z",
});

vi.mock("@/types/api/sdk.gen", () => ({
  acquireModelLeaseApiModelsLeasesPost: vi.fn(),
  listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet: vi.fn(),
  listModelLeasesApiModelsLeasesGet: vi.fn(),
  loadModelApiModelsLoadPost: vi.fn(),
  releaseModelLeaseApiModelsLeasesLeaseIdDelete: vi.fn(),
  renewModelLeaseApiModelsLeasesLeaseIdPatch: vi.fn(),
  unloadModelApiModelsUnloadPost: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({ apiClient: {} }));
vi.mock("@/services/crossTabEvents", () => ({ CROSS_TAB_EVENT_TYPE: { AUTH_LOGOUT: "auth.logout" } }));
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { subscribe: vi.fn(() => vi.fn()) },
}));
vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({ handleSuccess: vi.fn(), handleError: vi.fn() }),
}));
vi.mock("uuid", () => ({ v4: vi.fn(() => "11111111-1111-4111-8111-111111111111") }));

describe("useModelControl provider failure projection", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(apiSdk.listModelLeasesApiModelsLeasesGet).mockResolvedValue(listResult());
  });

  it.each(["load-failed", "keep-alive-failed", "unload-failed", "retry-pending", "unavailable"] as const)(
    "projects the %s provider failure state onto the model",
    async (state) => {
      vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).mockResolvedValue(
        apiResult({ failures: [failure(state)] }),
      );
      const { result } = renderHook(() => useModelControl(), { wrapper });

      await waitFor(() => expect(result.current.getModelState(modelId).providerFailureState).toBe(state));
    },
  );

  it("projects null when no failure is reported for the model", async () => {
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).mockResolvedValue(
      apiResult({ failures: [] }),
    );
    const { result } = renderHook(() => useModelControl(), { wrapper });

    await waitFor(() =>
      expect(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).toHaveBeenCalled(),
    );
    expect(result.current.getModelState(modelId).providerFailureState).toBeNull();
  });

  it("refreshes the provider failure projection on visibility return", async () => {
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet)
      .mockResolvedValueOnce(apiResult({ failures: [] }))
      .mockResolvedValue(apiResult({ failures: [failure("unavailable")] }));
    const { result } = renderHook(() => useModelControl(), { wrapper });
    await waitFor(() => expect(result.current.getModelState(modelId).providerFailureState).toBeNull());

    Object.defineProperty(document, "visibilityState", { value: "visible", configurable: true });
    act(() => document.dispatchEvent(new Event("visibilitychange")));

    await waitFor(() => expect(result.current.getModelState(modelId).providerFailureState).toBe("unavailable"));
  });
});

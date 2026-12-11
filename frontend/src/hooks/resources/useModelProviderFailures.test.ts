import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as apiSdk from "@/types/api/sdk.gen";
import type { ListModelLeaseProviderFailuresResponse } from "@/types/api/types.gen";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useModelProviderFailures } from "./useModelProviderFailures";

const modelId = trustedWireModelId("test-model");
const otherModelId = trustedWireModelId("other-model");
type ProviderFailuresApiResult = {
  data: ListModelLeaseProviderFailuresResponse;
  response: Response;
  request: Request;
};

const createDeferred = <T>() => {
  let resolve!: (value: T | PromiseLike<T>) => void;
  const promise = new Promise<T>((resolvePromise) => {
    resolve = resolvePromise;
  });
  return { promise, resolve };
};

const apiResult = <T>(data: T) => ({
  data,
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});

vi.mock("@/types/api/sdk.gen", () => ({
  listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet: vi.fn(),
}));
vi.mock("@/lib/api-client", () => ({ apiClient: {} }));

describe("useModelProviderFailures", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns null before any refresh has completed", () => {
    const { result } = renderHook(() => useModelProviderFailures());

    expect(result.current.getProviderFailureState(modelId)).toBeNull();
  });

  it("projects the fetched failure state onto the matching model only", async () => {
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet).mockResolvedValue(
      apiResult({
        failures: [
          // lint: stable-time-exempt - provider-failure projection fixture uses a fixed API-shaped timestamp independent of clock behavior
          { model_id: modelId, state: "unavailable", updated_at: "2026-08-04T00:00:00Z" },
        ],
      }),
    );
    const { result } = renderHook(() => useModelProviderFailures());

    await result.current.refreshProviderFailures();

    await waitFor(() => expect(result.current.getProviderFailureState(modelId)).toBe("unavailable"));
    expect(result.current.getProviderFailureState(otherModelId)).toBeNull();
  });

  it("keeps the previous projection when a refresh fails", async () => {
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet)
      .mockResolvedValueOnce(
        apiResult({
          // lint: stable-time-exempt - provider-failure projection fixture uses a fixed API-shaped timestamp independent of clock behavior
          failures: [{ model_id: modelId, state: "load-failed", updated_at: "2026-08-04T00:00:00Z" }],
        }),
      )
      .mockRejectedValueOnce(new Error("network lost"));
    const { result } = renderHook(() => useModelProviderFailures());

    await result.current.refreshProviderFailures();
    await waitFor(() => expect(result.current.getProviderFailureState(modelId)).toBe("load-failed"));

    await result.current.refreshProviderFailures();
    expect(result.current.getProviderFailureState(modelId)).toBe("load-failed");
  });

  it("ignores an older response that arrives after a newer refresh", async () => {
    const olderResponse = createDeferred<ProviderFailuresApiResult>();
    const newerResponse = createDeferred<ProviderFailuresApiResult>();
    vi.mocked(apiSdk.listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet)
      .mockReturnValueOnce(olderResponse.promise)
      .mockReturnValueOnce(newerResponse.promise);
    const { result } = renderHook(() => useModelProviderFailures());

    const olderRefresh = result.current.refreshProviderFailures();
    const newerRefresh = result.current.refreshProviderFailures();

    await act(async () => {
      newerResponse.resolve(
        apiResult({
          failures: [
            // lint: stable-time-exempt - provider-failure projection fixture uses a fixed API-shaped timestamp independent of clock behavior
            { model_id: modelId, state: "unavailable", updated_at: "2026-08-04T00:00:02Z" },
          ],
        }),
      );
      await newerRefresh;
    });
    await waitFor(() => expect(result.current.getProviderFailureState(modelId)).toBe("unavailable"));

    await act(async () => {
      olderResponse.resolve(
        apiResult({
          failures: [
            // lint: stable-time-exempt - provider-failure projection fixture uses a fixed API-shaped timestamp independent of clock behavior
            { model_id: modelId, state: "load-failed", updated_at: "2026-08-04T00:00:01Z" },
          ],
        }),
      );
      await olderRefresh;
    });

    expect(result.current.getProviderFailureState(modelId)).toBe("unavailable");
  });
});

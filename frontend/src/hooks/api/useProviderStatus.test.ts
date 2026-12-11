import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { ProviderRuntimeStatusResponse } from "@/types/api/types.gen";
import { trustedProviderId } from "@/types/semantic-types.gen";
import { useProviderStatus } from "./useProviderStatus";

const mockUseApiQuery = vi.fn();

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

const mockGetProviderStatus = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  getProviderStatusApiProvidersProviderIdStatusGet: (...args: unknown[]) => mockGetProviderStatus(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useProviderStatus", () => {
  const llamaSwapProviderId = trustedProviderId("llama-swap");
  const unsupportedProviderId = trustedProviderId("unsupported-provider");

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures query with provider-scoped key, refetch interval, and returns response data", async () => {
    const response: ProviderRuntimeStatusResponse = {
      provider_id: llamaSwapProviderId,
      supported: true,
      checked_at: "2026-07-11T00:00:00Z",
      performance: { sampled_at: "2026-07-11T00:00:00Z", gpus: [] },
    };
    const configCapture = createTestConfigCapture<{
      queryKey: unknown;
      queryFn: () => Promise<typeof response>;
      enabled: boolean;
      refetchInterval: number;
    }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);
    mockGetProviderStatus.mockResolvedValue({ data: response });

    renderHook(() => useProviderStatus(llamaSwapProviderId));
    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        queryKey: CACHE_KEYS.PROVIDER_STATUS(llamaSwapProviderId),
        enabled: true,
        refetchInterval: expect.any(Number),
      }),
    );
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockGetProviderStatus).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { provider_id: llamaSwapProviderId },
    });
  });

  it("passes enabled=false through to the query config", () => {
    mockUseApiQuery.mockImplementation((config) => config);

    renderHook(() => useProviderStatus(unsupportedProviderId, { enabled: false }));

    expect(mockUseApiQuery).toHaveBeenCalledWith(expect.objectContaining({ enabled: false, refetchInterval: false }));
  });

  it("surfaces provider status API errors", async () => {
    const error = new Error("failed");
    const configCapture = createTestConfigCapture<{ queryFn: () => Promise<unknown> }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);
    mockGetProviderStatus.mockRejectedValue(error);

    renderHook(() => useProviderStatus(llamaSwapProviderId));
    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(expect.objectContaining({ queryFn: expect.any(Function) }));

    await expect(config.queryFn()).rejects.toBe(error);
  });
});

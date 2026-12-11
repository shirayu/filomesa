import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { LlamaSwapConfigReadbackResponse } from "@/types/api/types.gen";
import { trustedDurationSeconds, trustedProviderId } from "@/types/semantic-types.gen";
import { useLlamaSwapConfig } from "./useLlamaSwapConfig";

const mockUseApiQuery = vi.fn();

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

const mockGetLlamaSwapConfig = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  getLlamaSwapConfigApiAdminProvidersProviderIdConfigGet: (...args: unknown[]) => mockGetLlamaSwapConfig(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useLlamaSwapConfig", () => {
  const providerId = trustedProviderId("llama-swap");

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures a provider-scoped readback query and uses the generated client", async () => {
    const response: LlamaSwapConfigReadbackResponse = {
      status: "available",
      version: "v255",
      health_check_timeout: { state: "explicit", seconds: 500 },
      global_send_loading_state: { state: "explicit", value: true },
      models: null,
      recommendation: {
        timeout: {
          status: "aligned",
          saved_stream_model_load_timeout_seconds: trustedDurationSeconds(500),
          recommended_stream_model_load_timeout_seconds: trustedDurationSeconds(120),
          upstream_health_timeout_seconds: trustedDurationSeconds(500),
          next_action: "none",
        },
        loading_state: {
          observed_global_send_loading_state: true,
          recommended_global_send_loading_state: true,
          status: "enabled",
          next_action: "none",
        },
      },
    };
    const configCapture = createTestConfigCapture<{
      queryKey: unknown;
      queryFn: () => Promise<typeof response>;
      enabled: boolean;
    }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);
    mockGetLlamaSwapConfig.mockResolvedValue({ data: response });

    renderHook(() => useLlamaSwapConfig(providerId, { enabled: true }));
    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining({
        queryKey: CACHE_KEYS.PROVIDER_LLAMA_SWAP_CONFIG(providerId),
        enabled: true,
        retry: false,
      }),
    );
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockGetLlamaSwapConfig).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { provider_id: providerId },
    });
  });

  it("does not enable readback while the dialog is closed", () => {
    mockUseApiQuery.mockImplementation((config) => config);

    renderHook(() => useLlamaSwapConfig(providerId, { enabled: false }));

    expect(mockUseApiQuery).toHaveBeenCalledWith(expect.objectContaining({ enabled: false }));
  });
});

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { useAllApiKeys, useApiKeyScopes, useApiKeys } from "./useApiKeys";

const mockUseApiQuery = vi.fn();

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => config,
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

interface CapturedQueryConfig {
  queryKey: unknown;
  staleTime: number;
  gcTime: number;
}

describe("useApiKeys cache config", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockUseApiQuery.mockImplementation((config) => config);
  });

  it("configures the user api keys query with API_KEYS cache options", () => {
    renderHook(() => useApiKeys());

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining<CapturedQueryConfig>({
        queryKey: [CACHE_KEYS.API_KEYS],
        staleTime: CACHE_CONFIG.API_KEYS.staleTime,
        gcTime: CACHE_CONFIG.API_KEYS.gcTime,
      }),
    );
  });

  it("configures the admin api keys query with API_KEYS cache options", () => {
    renderHook(() => useAllApiKeys());

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining<CapturedQueryConfig>({
        queryKey: [CACHE_KEYS.API_KEYS, "all"],
        staleTime: CACHE_CONFIG.API_KEYS.staleTime,
        gcTime: CACHE_CONFIG.API_KEYS.gcTime,
      }),
    );
  });

  it("configures the scopes query with API_KEYS cache options", () => {
    renderHook(() => useApiKeyScopes());

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining<CapturedQueryConfig>({
        queryKey: [CACHE_KEYS.API_KEY_SCOPES],
        staleTime: CACHE_CONFIG.API_KEYS.staleTime,
        gcTime: CACHE_CONFIG.API_KEYS.gcTime,
      }),
    );
  });
});

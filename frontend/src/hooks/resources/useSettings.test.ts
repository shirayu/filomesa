import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { CLIENT_ERROR_CODE, ClientCodedError } from "@/types/errors";
import {
  useRefreshLlmCatalog,
  useSystemSettings,
  useUpdateLlmCatalogSettings,
  useUpdateMediaSettings,
  useUpdateModelSelectorSettings,
} from "./useSettings";

const mockUseApiQuery = vi.fn();
const mockUseApiMutation = vi.fn();
const mockSetQueryData = vi.fn();
const mockInvalidateQueries = vi.fn();

vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({
    setQueryData: mockSetQueryData,
    invalidateQueries: mockInvalidateQueries,
  }),
}));

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

const mockGetSystemSettings = vi.fn();
const mockUpdateMediaSettings = vi.fn();
const mockUpdateModelSelectorSettings = vi.fn();
const mockUpdateLlmCatalogSettings = vi.fn();
const mockRefreshLlmCatalog = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  getSystemSettingsApiAdminSettingsGet: (...args: unknown[]) => mockGetSystemSettings(...args),
  updateMediaSettingsApiAdminSettingsMediaPut: (...args: unknown[]) => mockUpdateMediaSettings(...args),
  updateModelSelectorSettingsApiAdminSettingsModelSelectorPut: (...args: unknown[]) =>
    mockUpdateModelSelectorSettings(...args),
  updateLlmCatalogSettingsApiAdminSettingsLlmCatalogPut: (...args: unknown[]) => mockUpdateLlmCatalogSettings(...args),
  refreshLlmCatalogApiAdminSettingsLlmCatalogRefreshPost: (...args: unknown[]) => mockRefreshLlmCatalog(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useSettings hooks", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures system settings query with cache options", async () => {
    const response = { feature_flags: { chat: true } };
    mockUseApiQuery.mockImplementation((config) => config);
    mockGetSystemSettings.mockResolvedValue({ data: response });

    renderHook(() => useSystemSettings());
    const config = mockUseApiQuery.mock.calls[0][0] satisfies {
      queryKey: unknown;
      queryFn: () => Promise<typeof response>;
      staleTime: number;
      gcTime: number;
    };

    expect(config.queryKey).toEqual(CACHE_KEYS.SYSTEM_SETTINGS);
    expect(config.staleTime).toBe(CACHE_CONFIG.CONFIG.staleTime);
    expect(config.gcTime).toBe(CACHE_CONFIG.CONFIG.gcTime);
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockGetSystemSettings).toHaveBeenCalledWith({
      client: { name: "api-client" },
    });
  });

  it("surfaces system settings query errors", async () => {
    const error = new Error("failed");
    mockUseApiQuery.mockImplementation((config) => config);
    mockGetSystemSettings.mockRejectedValue(error);

    renderHook(() => useSystemSettings());
    const config = mockUseApiQuery.mock.calls[0][0] satisfies { queryFn: () => Promise<unknown> };

    await expect(config.queryFn()).rejects.toBe(error);
  });

  it("uses region-specific settings update endpoints", async () => {
    const response = {};
    mockUseApiMutation.mockImplementation((config) => config);
    mockUpdateMediaSettings.mockResolvedValue({ data: response });
    mockUpdateModelSelectorSettings.mockResolvedValue({ data: response });

    renderHook(() => useUpdateMediaSettings());
    renderHook(() => useUpdateModelSelectorSettings());

    const [mediaConfig, modelSelectorConfig] = mockUseApiMutation.mock.calls.map((call) => call[0]) satisfies Array<{
      mutationFn: (data: unknown) => Promise<unknown>;
      failurePolicy: { reasonSpecificOperationMessage?: string };
    }>;

    const mediaPayload = { small_image_quality: 90 };
    const modelSelectorPayload = {
      context_window_overrides: [],
    };

    await expect(mediaConfig.mutationFn(mediaPayload)).resolves.toEqual(response);
    await expect(modelSelectorConfig.mutationFn(modelSelectorPayload)).resolves.toEqual(response);

    expect(mockUpdateMediaSettings).toHaveBeenCalledWith({ client: { name: "api-client" }, body: mediaPayload });
    expect(mockUpdateModelSelectorSettings).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: modelSelectorPayload,
    });
    expect(mediaConfig.failurePolicy.reasonSpecificOperationMessage).toBe("client-coded");
    expect(modelSelectorConfig.failurePolicy.reasonSpecificOperationMessage).toBe("client-coded");
  });

  it.each([
    ["media", () => useUpdateMediaSettings(), mockUpdateMediaSettings, { small_image_quality: 90 }, "media"],
    [
      "model selector",
      () => useUpdateModelSelectorSettings(),
      mockUpdateModelSelectorSettings,
      {
        context_window_overrides: [],
      },
      "model-selector",
    ],
    ["llm catalog", () => useUpdateLlmCatalogSettings(), mockUpdateLlmCatalogSettings, {}, "llm-catalog"],
  ] as const)(
    "rejects with a recognized client code when the %s update response has no data",
    async (_label, useHook, mockUpdateFn, payload, endpoint) => {
      mockUseApiMutation.mockImplementation((config) => config);
      mockUpdateFn.mockResolvedValue({ data: undefined });

      renderHook(() => useHook());
      const config = mockUseApiMutation.mock.calls[0][0] satisfies {
        mutationFn: (data: unknown) => Promise<unknown>;
      };

      await expect(config.mutationFn(payload)).rejects.toMatchObject({
        code: CLIENT_ERROR_CODE.SETTINGS_UPDATE_RESPONSE_MISSING,
        context: { endpoint, responseDataPresent: false },
      });
      await expect(config.mutationFn(payload)).rejects.toBeInstanceOf(ClientCodedError);
    },
  );

  it("uses the admin endpoint for an immediate LiteLLM catalog refresh", async () => {
    const response = { refreshed: true, model_count: 42 };
    mockUseApiMutation.mockImplementation((config) => config);
    mockRefreshLlmCatalog.mockResolvedValue({ data: response });

    renderHook(() => useRefreshLlmCatalog());
    const config = mockUseApiMutation.mock.calls[0][0] satisfies {
      mutationFn: () => Promise<typeof response>;
      failurePolicy: { reasonSpecificOperationMessage?: string };
    };

    await expect(config.mutationFn()).resolves.toEqual(response);
    expect(mockRefreshLlmCatalog).toHaveBeenCalledWith({ client: { name: "api-client" } });
    expect(config.failurePolicy.reasonSpecificOperationMessage).toBe("client-coded");
  });

  it("rejects with a recognized client code when the catalog refresh response has no data", async () => {
    mockUseApiMutation.mockImplementation((config) => config);
    mockRefreshLlmCatalog.mockResolvedValue({ data: undefined });

    renderHook(() => useRefreshLlmCatalog());
    const config = mockUseApiMutation.mock.calls[0][0] satisfies {
      mutationFn: () => Promise<unknown>;
    };

    await expect(config.mutationFn()).rejects.toMatchObject({
      code: CLIENT_ERROR_CODE.SETTINGS_CATALOG_REFRESH_RESPONSE_MISSING,
      context: { responseDataPresent: false },
    });
    await expect(config.mutationFn()).rejects.toBeInstanceOf(ClientCodedError);
  });
});

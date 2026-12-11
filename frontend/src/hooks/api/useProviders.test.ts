import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { CreateProviderRequestWritable, UpdateProviderRequestWritable } from "@/types/api/types.gen";
import { type ProviderId, trustedProviderId } from "@/types/semantic-types.gen";
import { useCreateProvider, useDeleteProvider, useProviders, useUpdateProvider } from "./useProviders";

const mockUseApiQuery = vi.fn();
const mockUseApiMutation = vi.fn();

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mockUseApiQuery(config),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

const mockListProviders = vi.fn();
const mockCreateProvider = vi.fn();
const mockUpdateProvider = vi.fn();
const mockDeleteProvider = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listProvidersApiAdminProvidersGet: (...args: unknown[]) => mockListProviders(...args),
  createProviderApiAdminProvidersPost: (...args: unknown[]) => mockCreateProvider(...args),
  updateProviderApiAdminProvidersProviderIdPut: (...args: unknown[]) => mockUpdateProvider(...args),
  deleteProviderApiAdminProvidersProviderIdDelete: (...args: unknown[]) => mockDeleteProvider(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useProviders hooks", () => {
  const providerId = trustedProviderId("provider-1");

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("configures providers query with includeInactive and returns response data", async () => {
    const response = { providers: [{ id: providerId }] };
    const configCapture = createTestConfigCapture<{
      queryKey: unknown;
      queryFn: () => Promise<typeof response>;
    }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);
    mockListProviders.mockResolvedValue({ data: response });

    renderHook(() => useProviders(false));
    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(
      expect.objectContaining({ queryKey: [...CACHE_KEYS.PROVIDERS, false], queryFn: expect.any(Function) }),
    );
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockListProviders).toHaveBeenCalledWith({
      client: { name: "api-client" },
      query: { include_inactive: false },
    });
  });

  it("surfaces provider list API errors", async () => {
    const error = new Error("failed");
    const configCapture = createTestConfigCapture<{ queryFn: () => Promise<unknown> }>();
    mockUseApiQuery.mockImplementation(configCapture.capture);
    mockListProviders.mockRejectedValue(error);

    renderHook(() => useProviders());
    const config = configCapture.get();

    expect(mockUseApiQuery).toHaveBeenCalledWith(expect.objectContaining({ queryFn: expect.any(Function) }));

    await expect(config.queryFn()).rejects.toBe(error);
  });

  it("configures create provider mutation", async () => {
    const payload: CreateProviderRequestWritable = {
      id: providerId,
      name: "OpenAI",
      provider_type: "openai_compatible",
      base_url: "https://api.openai.com/v1",
    };
    const configCapture = createTestConfigCapture<{
      mutationFn: (data: CreateProviderRequestWritable) => Promise<{ id: ProviderId }>;
      successMessage: string;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    mockCreateProvider.mockResolvedValue({ data: { id: providerId } });

    renderHook(() => useCreateProvider());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "Provider created successfully",
        failurePolicy: {
          kind: "report",
          source: "settings",
          operationMessage: "Failed to create provider",
          dedupeScope: "provider-create",
        },
      }),
    );
    await expect(config.mutationFn(payload)).resolves.toEqual({ id: providerId });
    expect(mockCreateProvider).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: payload,
    });
  });

  it("configures update provider mutation", async () => {
    const payload: UpdateProviderRequestWritable = { name: "Updated" };
    const configCapture = createTestConfigCapture<{
      mutationFn: (data: { id: ProviderId } & UpdateProviderRequestWritable) => Promise<{ id: ProviderId }>;
      successMessage: string;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    mockUpdateProvider.mockResolvedValue({ data: { id: providerId } });

    renderHook(() => useUpdateProvider());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "Provider updated successfully",
        failurePolicy: {
          kind: "report",
          source: "settings",
          operationMessage: "Failed to update provider",
          dedupeScope: "provider-update",
        },
      }),
    );
    await expect(config.mutationFn({ id: providerId, ...payload })).resolves.toEqual({ id: providerId });
    expect(mockUpdateProvider).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { provider_id: providerId },
      body: payload,
    });
  });

  it("configures delete provider mutation", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (id: ProviderId) => Promise<{ success: boolean }>;
      successMessage: string;
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    mockDeleteProvider.mockResolvedValue({ data: { success: true } });

    renderHook(() => useDeleteProvider());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        mutationFn: expect.any(Function),
        successMessage: "Provider deleted successfully",
        failurePolicy: {
          kind: "report",
          source: "settings",
          operationMessage: "Failed to delete provider",
          dedupeScope: "provider-delete",
        },
      }),
    );
    await expect(config.mutationFn(providerId)).resolves.toEqual({ success: true });
    expect(mockDeleteProvider).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { provider_id: providerId },
    });
  });
});

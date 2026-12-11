import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildApiKeyId, buildUserId } from "@/test/utils/semantic-type-builders";
import * as apiSdk from "@/types/api/sdk.gen";
import { parseApiKeyId } from "@/types/semantic-types.gen";
import { useAllApiKeys, useApiKeyScopes, useApiKeys, useCreateApiKey, useDeactivateApiKey } from "./useApiKeys";

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

vi.mock("@/types/api/sdk.gen", () => ({
  listApiKeysAuthKeysGet: vi.fn(),
  listAllApiKeysApiAdminKeysGet: vi.fn(),
  getApiKeyScopesAuthKeysScopesGet: vi.fn(),
  createApiKeyAuthKeysPost: vi.fn(),
  deactivateApiKeyAuthKeysApiKeyIdDelete: vi.fn(),
}));

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </MemoryRouter>
  );
};

describe("useApiKeys", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns api keys on success", async () => {
    const queryClient = new QueryClient();
    const mockListApiKeys = vi.mocked(apiSdk.listApiKeysAuthKeysGet);
    mockListApiKeys.mockResolvedValue({
      data: {
        api_keys: [
          {
            id: buildApiKeyId("key-1"),
            name: "Key 1",
            scope: "user",
            is_active: true,
            last_used_at: null,
            expires_at: null,
            created_at: "2024-01-01T00:00:00Z",
            created_by: buildUserId("user-1"),
          },
        ],
      },
      error: undefined,
      response: new Response(),
      request: new Request("http://test"),
    });

    const { result } = renderHook(() => useApiKeys(), {
      wrapper: createWrapper(queryClient),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual({
      api_keys: [
        {
          id: buildApiKeyId("key-1"),
          name: "Key 1",
          scope: "user",
          is_active: true,
          last_used_at: null,
          expires_at: null,
          created_at: "2024-01-01T00:00:00Z",
          created_by: buildUserId("user-1"),
        },
      ],
    });
    expect(mockListApiKeys).toHaveBeenCalledWith({ client: {} });
  });

  it("surfaces errors from api key scopes", async () => {
    const queryClient = new QueryClient();
    const error = { status: 404 };
    const mockScopes = vi.mocked(apiSdk.getApiKeyScopesAuthKeysScopesGet);
    mockScopes.mockRejectedValue(error);

    const { result } = renderHook(() => useApiKeyScopes(), {
      wrapper: createWrapper(queryClient),
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(result.current.error).toBe(error);
    expect(mockScopes).toHaveBeenCalledWith({ client: {} });
  });

  it("can disable the scopes query for hidden dialogs", () => {
    const queryClient = new QueryClient();

    renderHook(() => useApiKeyScopes({ enabled: false }), {
      wrapper: createWrapper(queryClient),
    });

    expect(vi.mocked(apiSdk.getApiKeyScopesAuthKeysScopesGet)).not.toHaveBeenCalled();
  });

  it("useAllApiKeys fetches all api keys and passes the correct cache key", async () => {
    const queryClient = new QueryClient();
    const mockListAll = vi.mocked(apiSdk.listAllApiKeysApiAdminKeysGet);
    mockListAll.mockResolvedValue({
      data: { api_keys: [] },
      error: undefined,
      response: new Response(),
      request: new Request("http://test"),
    });

    const { result } = renderHook(() => useAllApiKeys(), {
      wrapper: createWrapper(queryClient),
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual({ api_keys: [] });
    expect(mockListAll).toHaveBeenCalledWith({ client: {} });
  });

  it("useCreateApiKey calls createApiKeyAuthKeysPost with the request body", async () => {
    const queryClient = new QueryClient();
    const mockCreate = vi.mocked(apiSdk.createApiKeyAuthKeysPost);
    const createdKey = {
      api_key: "sk-abc123",
      info: {
        id: buildApiKeyId("new-key"),
        name: "My Key",
        scope: "user" as const,
        is_active: true,
        last_used_at: null,
        expires_at: null,
        created_at: "2024-01-01T00:00:00Z",
        created_by: buildUserId("user-1"),
      },
    };
    mockCreate.mockResolvedValue({
      data: createdKey,
      error: undefined,
      response: new Response(),
      request: new Request("http://test"),
    });

    const { result } = renderHook(() => useCreateApiKey(), {
      wrapper: createWrapper(queryClient),
    });

    await act(async () => {
      result.current.mutate({ name: "My Key", scope: "user" });
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(mockCreate).toHaveBeenCalledWith({
      client: {},
      body: { name: "My Key", scope: "user" },
    });
  });

  it("useDeactivateApiKey calls deactivateApiKeyAuthKeysApiKeyIdDelete with the key id", async () => {
    const queryClient = new QueryClient();
    const mockDeactivate = vi.mocked(apiSdk.deactivateApiKeyAuthKeysApiKeyIdDelete);
    mockDeactivate.mockResolvedValue({
      data: { message: "Deactivated", deactivated_key_id: buildApiKeyId("00000000-0000-4000-8000-000000000004") },
      error: undefined,
      response: new Response(),
      request: new Request("http://test"),
    });

    const { result } = renderHook(() => useDeactivateApiKey(), {
      wrapper: createWrapper(queryClient),
    });

    await act(async () => {
      result.current.mutate(parseApiKeyId("00000000-0000-4000-8000-000000000004"));
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(mockDeactivate).toHaveBeenCalledWith({
      client: {},
      path: { api_key_id: "00000000-0000-4000-8000-000000000004" },
    });
  });

  it("useCreateApiKey surfaces mutation errors", async () => {
    const queryClient = new QueryClient();
    const mockCreate = vi.mocked(apiSdk.createApiKeyAuthKeysPost);
    const error = { status: 422, message: "Validation error" };
    mockCreate.mockRejectedValue(error);

    const { result } = renderHook(() => useCreateApiKey(), {
      wrapper: createWrapper(queryClient),
    });

    await act(async () => {
      result.current.mutate({ name: "", scope: "user" });
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
  });
});

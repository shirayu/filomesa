import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { NotificationPortAdapter } from "@/features/notifications/NotificationPortAdapter";
import { NotificationProvider } from "@/features/notifications/NotificationProvider";
import i18n from "@/lib/i18n";
import { buildAuthSessionId } from "@/test/utils/semantic-type-builders";
import * as apiSdk from "@/types/api/sdk.gen";
import type { AuthSessionsResponse } from "@/types/api/types.gen";
import { useAuthSessions, useRevokeAuthSession } from "./useAuthSessions";

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

vi.mock("@/types/api/sdk.gen", () => ({
  listSessionsAuthSessionsGet: vi.fn(),
  revokeSessionAuthSessionsAuthSessionIdDelete: vi.fn(),
}));

const createWrapper =
  (queryClient: QueryClient) =>
  ({ children }: { children: ReactNode }) => (
    <I18nextProvider i18n={i18n}>
      <MemoryRouter>
        <QueryClientProvider client={queryClient}>
          <NotificationProvider>
            <NotificationPortAdapter>{children}</NotificationPortAdapter>
          </NotificationProvider>
        </QueryClientProvider>
      </MemoryRouter>
    </I18nextProvider>
  );

const sessionId = buildAuthSessionId("00000000-0000-4000-8000-000000000031");
const sessions: AuthSessionsResponse = {
  sessions: [
    {
      auth_session_id: sessionId,
      created_at: "2026-11-17T12:00:00Z",
      last_seen_at: "2026-11-17T12:30:00Z",
      expires_at: new Date(Date.now() + 30 * 24 * 60 * 60 * 1000).toISOString(),
      is_current: false,
      device_label: "Firefox on Linux",
    },
  ],
};

describe("auth session hooks", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("loads the generated sessions response into the auth sessions cache", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    vi.mocked(apiSdk.listSessionsAuthSessionsGet).mockResolvedValue({
      data: sessions,
      error: undefined,
      response: new Response(),
      request: new Request("http://test"),
    });

    const { result } = renderHook(() => useAuthSessions(), { wrapper: createWrapper(queryClient) });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toEqual(sessions);
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_SESSIONS)).toEqual(sessions);
    expect(apiSdk.listSessionsAuthSessionsGet).toHaveBeenCalledWith({ client: { name: "api-client" } });
  });

  it("does not call the list API while the sessions query is disabled", () => {
    const queryClient = new QueryClient();
    const { result } = renderHook(() => useAuthSessions({ enabled: false }), {
      wrapper: createWrapper(queryClient),
    });

    expect(result.current.isEnabled).toBe(false);
    expect(apiSdk.listSessionsAuthSessionsGet).not.toHaveBeenCalled();
  });

  it("passes the branded session ID to revoke and invalidates the sessions cache on success", async () => {
    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    queryClient.setQueryData(CACHE_KEYS.AUTH_SESSIONS, sessions);
    vi.mocked(apiSdk.revokeSessionAuthSessionsAuthSessionIdDelete).mockResolvedValue({
      data: undefined,
      error: undefined,
      response: new Response(null, { status: 204 }),
      request: new Request("http://test"),
    });

    const { result } = renderHook(() => useRevokeAuthSession(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      await result.current.mutateAsync(sessionId);
    });

    expect(apiSdk.revokeSessionAuthSessionsAuthSessionIdDelete).toHaveBeenCalledWith({
      client: { name: "api-client" },
      path: { auth_session_id: sessionId },
    });
    expect(queryClient.getQueryState(CACHE_KEYS.AUTH_SESSIONS)?.isInvalidated).toBe(true);
  });

  it("keeps the sessions cache valid when revoke fails", async () => {
    const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
    queryClient.setQueryData(CACHE_KEYS.AUTH_SESSIONS, sessions);
    const error = { status: 500, message: "revoke failed" };
    vi.mocked(apiSdk.revokeSessionAuthSessionsAuthSessionIdDelete).mockRejectedValue(error);

    const { result } = renderHook(() => useRevokeAuthSession(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      await expect(result.current.mutateAsync(sessionId)).rejects.toBe(error);
    });

    expect(result.current.isError).toBe(true);
    expect(result.current.error).toBe(error);
    expect(queryClient.getQueryState(CACHE_KEYS.AUTH_SESSIONS)?.isInvalidated).toBe(false);
  });
});

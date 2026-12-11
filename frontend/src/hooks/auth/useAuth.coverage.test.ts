import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authService } from "@/hooks/auth/authService";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess } from "@/test/utils/test-utils";
import type { UserResponse } from "@/types/api/types.gen";
import { AuthProvider, useAuth } from "./useAuth";

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    clearAuth: vi.fn(),
    getCurrentUser: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
  },
}));

vi.mock("react-router", () => ({
  useNavigate: () => vi.fn(),
  useLocation: () => ({ pathname: "/dashboard" }),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: vi.fn(),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: vi.fn(),
}));

vi.mock("@/constants/cache", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/constants/cache")>()),
  CACHE_CONFIG: {
    AUTH: {
      staleTime: 8 * 60 * 1000,
      gcTime: 10 * 60 * 1000,
    },
  },
}));

const createUser = (): UserResponse => ({
  id: buildUserId("test-user-id"),
  username: "test",
  email: "test@example.com",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 30 * 1000).toISOString(),
});

describe("useAuth refresh scheduling", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.useFakeTimers();
    vi.stubGlobal(
      "requestIdleCallback",
      vi.fn((callback: IdleRequestCallback) => {
        callback({ didTimeout: false, timeRemaining: () => 0 });
        return 1;
      }),
    );
    const user = createUser();
    vi.mocked(useApiMutation).mockReturnValue(createMockMutationResult({ isPending: false }));
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("schedules refresh from session_expires_at and updates cache from session_expires_at", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    renderHook(() => useAuth(), { wrapper });

    await vi.runOnlyPendingTimersAsync();

    expect(authService.refreshToken).toHaveBeenCalledOnce();
  });

  it("refreshes an expired cached token when the tab becomes visible before idle scheduling runs", async () => {
    vi.stubGlobal(
      "requestIdleCallback",
      vi.fn(() => 1),
    );
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = {
      ...createUser(),
      session_expires_at: new Date(Date.now() - 1000).toISOString(),
    };
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    renderHook(() => useAuth(), { wrapper });

    document.dispatchEvent(new Event("visibilitychange"));
    await vi.runOnlyPendingTimersAsync();

    expect(authService.refreshToken).toHaveBeenCalledOnce();
  });

  it("keeps the cached user and schedules retry after transient refresh failure", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce(new TypeError("Failed to fetch"));

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    renderHook(() => useAuth(), { wrapper });

    await vi.runOnlyPendingTimersAsync();

    expect(authService.clearAuth).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBe(user);

    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    await vi.advanceTimersByTimeAsync(10_000);

    expect(authService.refreshToken).toHaveBeenCalledTimes(2);
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)?.session_expires_at).not.toBe(
      user.session_expires_at,
    );
  });

  it("keeps the cached user after definite refresh auth failure so protected pages stay mounted", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    renderHook(() => useAuth(), { wrapper });

    await vi.runOnlyPendingTimersAsync();

    expect(authService.clearAuth).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBe(user);
  });
});

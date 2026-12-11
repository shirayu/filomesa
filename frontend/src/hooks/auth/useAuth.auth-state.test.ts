import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQueryLoading, createMockQuerySuccess } from "@/test/utils/test-utils";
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

const user: UserResponse = {
  id: buildUserId("test-user-id"),
  username: "test",
  email: "test@example.com",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};

describe("useAuth auth state", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
    vi.mocked(useApiMutation).mockReturnValue(createMockMutationResult({ isPending: false }));
  });

  it("is unauthenticated when the auth query has no user", () => {
    const queryClient = new QueryClient();
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(null));

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.authStatus).toBe("unauthenticated");
    expect(result.current.isAuthenticated).toBe(false);
  });

  it("is authenticated when the auth query has a user", () => {
    const queryClient = new QueryClient();
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.authStatus).toBe("authenticated");
    expect(result.current.isAuthenticated).toBe(true);
    expect(result.current.user).toBe(user);
  });

  it("marks the current session as expired when auth recovery requires login", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    await act(async () => {
      await authRecoveryService.recover(queryClient);
    });

    expect(result.current.authStatus).toBe("expired");
    expect(result.current.isAuthenticated).toBe(true);
  });

  it("starts expired when auth recovery required login before provider mount", () => {
    const queryClient = new QueryClient();
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));

    authRecoveryService.requireAuth(new Error("expired before provider mount"));

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.authStatus).toBe("expired");
    expect(result.current.isAuthenticated).toBe(true);
  });

  it("returns to authenticated when auth recovery succeeds after auth was required", async () => {
    const queryClient = new QueryClient();
    const futureUser = {
      ...user,
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    };
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, futureUser);
    vi.mocked(authService.refreshToken)
      .mockRejectedValueOnce({ status: 401 })
      .mockResolvedValueOnce({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });
    vi.mocked(authService.getCurrentUser).mockRejectedValueOnce({ status: 401 });
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(futureUser));

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    await act(async () => {
      await authRecoveryService.recover(queryClient);
    });
    expect(result.current.authStatus).toBe("expired");

    let recovered = false;
    await act(async () => {
      recovered = (await authRecoveryService.recover(queryClient)).status === "recovered";
    });

    expect(recovered).toBe(true);
    await waitFor(() => expect(result.current.authStatus).toBe("authenticated"));
  });

  it("invalidates the auth query when an authenticated page becomes visible", () => {
    const queryClient = new QueryClient();
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries").mockResolvedValue();
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    renderHook(() => useAuth(), { wrapper });
    invalidateQueries.mockClear();

    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.AUTH_USER });
  });

  it("is loading while the auth query is in-flight", () => {
    const queryClient = new QueryClient();
    vi.mocked(useApiQuery).mockReturnValue(createMockQueryLoading<UserResponse | null, Error>());

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.isLoading).toBe(true);
    expect(result.current.isAuthenticated).toBe(false);
    expect(result.current.authStatus).toBe("unauthenticated");
  });

  it("exposes isLoggingIn while login mutation is pending", () => {
    const queryClient = new QueryClient();
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(null));
    let callIndex = 0;
    vi.mocked(useApiMutation).mockImplementation(() => {
      const isPending = callIndex++ === 0; // first call is loginMutation
      return createMockMutationResult({ isPending });
    });

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.isLoggingIn).toBe(true);
    expect(result.current.isLoggingOut).toBe(false);
  });

  it("exposes isLoggingOut while logout mutation is pending", () => {
    const queryClient = new QueryClient();
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));
    let callIndex = 0;
    vi.mocked(useApiMutation).mockImplementation(() => {
      const isPending = callIndex++ === 1; // second call is logoutMutation
      return createMockMutationResult({ isPending });
    });

    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(
        QueryClientProvider,
        { client: queryClient },
        React.createElement(AuthProvider, null, children),
      );
    const { result } = renderHook(() => useAuth(), { wrapper });

    expect(result.current.isLoggingIn).toBe(false);
    expect(result.current.isLoggingOut).toBe(true);
  });
});

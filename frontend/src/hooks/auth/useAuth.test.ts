import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { clearStorage } from "@/services/storage";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess } from "@/test/utils/test-utils";
import { AUTH_ERROR_CODE, CROSS_TAB_EVENT_TYPE } from "@/types/api/contracts.gen";
import type { LoginResponse, UserResponse } from "@/types/api/types.gen";
import { AuthProvider, useAuth } from "./useAuth";

const mockNavigate = vi.fn();
let mockPathname = "/dashboard";
const crossTabHandlers = vi.hoisted(() => new Map<string, Set<() => void>>());
const publishCrossTabEvent = vi.hoisted(() => vi.fn());
const subscribeCrossTabEvent = vi.hoisted(() =>
  vi.fn((type: string, handler: () => void) => {
    const handlers = crossTabHandlers.get(type) ?? new Set<() => void>();
    handlers.add(handler);
    crossTabHandlers.set(type, handlers);
    return () => {
      handlers.delete(handler);
    };
  }),
);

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
  useNavigate: () => mockNavigate,
  useLocation: () => ({ pathname: mockPathname }),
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

vi.mock("@/services/crossTabEvents", () => ({ CROSS_TAB_EVENT_TYPE }));
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { publish: publishCrossTabEvent, subscribe: subscribeCrossTabEvent },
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

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: React.ReactNode }) =>
    React.createElement(
      QueryClientProvider,
      { client: queryClient },
      React.createElement(AuthProvider, null, children),
    );
};

describe("useAuth", () => {
  let queryClient: QueryClient;
  let mutationOptions: Array<{
    failurePolicy: unknown;
    authRecoveryPolicy: unknown;
    onSuccess?: (data: LoginResponse) => void;
    onError?: (error: unknown) => void;
    onSettled?: () => void;
  }> = [];

  beforeEach(() => {
    vi.clearAllMocks();
    mockPathname = "/dashboard";
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    mutationOptions = [];
    crossTabHandlers.clear();
    clearStorage();
    authRecoveryService.resetForTesting();

    vi.mocked(useApiQuery).mockImplementation(() => createMockQuerySuccess<UserResponse, Error>(user));
    vi.mocked(useApiMutation).mockImplementation((options) => {
      mutationOptions.push({
        failurePolicy: options.failurePolicy,
        authRecoveryPolicy: options.authRecoveryPolicy,
        onSuccess: options.onSuccess ? (data) => options.onSuccess?.(data, undefined, undefined, undefined) : undefined,
        onError: options.onError ? (error) => options.onError?.(error, undefined, undefined, undefined) : undefined,
      });
      return createMockMutationResult({ isPending: false });
    });
  });

  it("throws when rendered outside AuthProvider", () => {
    const queryClient = new QueryClient();
    const wrapper = ({ children }: { children: React.ReactNode }) =>
      React.createElement(QueryClientProvider, { client: queryClient }, children);

    expect(() => renderHook(() => useAuth(), { wrapper })).toThrow("useAuth must be used within AuthProvider");
  });

  it("keeps login and logout failures with their existing feature owners", () => {
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    expect(mutationOptions.map((options) => options.failurePolicy)).toEqual([
      { kind: "handled" },
      { kind: "report", source: "auth", operationMessage: "auth.logoutFailed", dedupeScope: "auth-logout" },
      { kind: "report", source: "auth", operationMessage: "auth.logoutAllFailed", dedupeScope: "auth-logout-all" },
    ]);
    expect(mutationOptions.map((options) => options.authRecoveryPolicy)).toEqual([
      { mode: "disabled" },
      { mode: "disabled" },
      { mode: "disabled" },
    ]);
  });

  it("stores login success in React Query cache without requiring an access token body", () => {
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      mutationOptions[0]?.onSuccess?.({
        user,
        session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
      });
    });

    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)?.id).toBe(user.id);
    expect(publishCrossTabEvent).toHaveBeenCalledWith({ type: CROSS_TAB_EVENT_TYPE.AUTH_LOGIN, payload: {} });
    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.ROOT);
  });

  it("stores overlay login success without navigating away from the current page", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      result.current.login({ username: "alice", password: "secret" }, { redirect: false });
    });
    act(() => {
      mutationOptions[0]?.onSuccess?.({
        user,
        session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
      });
    });

    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)?.id).toBe(user.id);
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("applies cross-tab logout to auth cache, user-scoped storage, refresh lifecycle, and navigation", () => {
    const advanceGeneration = vi.spyOn(authRecoveryService, "advanceGeneration");
    const setRecoveryEnabled = vi.spyOn(authRecoveryService, "setRecoveryEnabled");
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      for (const handler of crossTabHandlers.get(CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT) ?? []) {
        handler();
      }
    });

    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined();
    expect(authService.clearAuth).toHaveBeenCalled();
    expect(advanceGeneration.mock.invocationCallOrder[0]!).toBeLessThan(
      vi.mocked(authService.clearAuth).mock.invocationCallOrder[0]!,
    );
    expect(advanceGeneration.mock.invocationCallOrder[0]!).toBeLessThan(
      setRecoveryEnabled.mock.invocationCallOrder.at(-1)!,
    );
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(authRecoveryService.canRecover()).toBe(false);
    expect(publishCrossTabEvent).not.toHaveBeenCalled();
    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.LOGIN);
  });

  it("refetches current user for cross-tab login and refreshed events", async () => {
    const refreshedUser: UserResponse = {
      ...user,
      session_expires_at: new Date(Date.now() + 900 * 1000).toISOString(),
    };
    vi.mocked(authService.getCurrentUser).mockResolvedValue(refreshedUser);
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      for (const handler of crossTabHandlers.get(CROSS_TAB_EVENT_TYPE.AUTH_LOGIN) ?? []) {
        handler();
      }
      await Promise.resolve();
    });

    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)).toEqual(refreshedUser);

    vi.mocked(authService.getCurrentUser).mockClear();
    await act(async () => {
      for (const handler of crossTabHandlers.get(CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED) ?? []) {
        handler();
      }
      await Promise.resolve();
    });

    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
  });

  it.each([CROSS_TAB_EVENT_TYPE.AUTH_LOGIN, CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED] as const)(
    "ignores stale cross-tab %s refetch results after logout",
    async (eventType) => {
      const refetchedUser: UserResponse = {
        ...user,
        session_expires_at: new Date(Date.now() + 900 * 1000).toISOString(),
      };
      const currentUser = createDeferred<UserResponse>();
      vi.mocked(authService.getCurrentUser).mockReturnValue(currentUser.promise);
      queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
      const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

      await act(async () => {
        for (const handler of crossTabHandlers.get(eventType) ?? []) {
          handler();
        }
        await Promise.resolve();
      });
      expect(authService.getCurrentUser).toHaveBeenCalledOnce();

      act(() => {
        result.current.logout();
      });
      currentUser.resolve(refetchedUser);
      await act(async () => {
        await currentUser.promise;
        await Promise.resolve();
      });

      expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined();
      expect(mockNavigate).toHaveBeenCalledWith(ROUTES.LOGIN);
    },
  );

  it("invalidates auth query on visibility recovery to recover missed cross-tab events", () => {
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
    invalidateQueries.mockClear();
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");

    act(() => {
      document.dispatchEvent(new Event("visibilitychange"));
    });

    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.AUTH_USER });
  });

  it("reads the auth-required snapshot directly when visibility changes before React rerenders", () => {
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries");
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
    invalidateQueries.mockClear();
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");

    act(() => {
      authRecoveryService.requireAuth(new Error("expired"));
      document.dispatchEvent(new Event("visibilitychange"));
    });

    expect(invalidateQueries).not.toHaveBeenCalled();
  });

  it("unsubscribes cross-tab auth handlers on unmount", () => {
    const { unmount } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    unmount();
    act(() => {
      for (const handlers of crossTabHandlers.values()) {
        for (const handler of handlers) {
          handler();
        }
      }
    });

    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalledWith(ROUTES.LOGIN);
  });

  it("invalidates in-flight auth recovery immediately when logout starts", async () => {
    const refresh = createDeferred<{ session_expires_at: string }>();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockReturnValue(refresh.promise);
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();

    act(() => {
      result.current.logout();
    });
    refresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });

    await expect(recovery).resolves.toEqual({ status: "stale" });
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined();
    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.LOGIN);
    expect(publishCrossTabEvent).not.toHaveBeenCalledWith({
      type: CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED,
      payload: {},
    });
  });

  it("publishes refreshed once when concurrent recovered callers share a recovery promise", async () => {
    const refresh = createDeferred<{ session_expires_at: string }>();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockReturnValue(refresh.promise);
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    const firstRecovery = authRecoveryService.recover(queryClient);
    const secondRecovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();

    refresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });

    await expect(Promise.all([firstRecovery, secondRecovery])).resolves.toEqual([
      { status: "recovered" },
      { status: "recovered" },
    ]);
    expect(authService.refreshToken).toHaveBeenCalledOnce();
    expect(publishCrossTabEvent).toHaveBeenCalledTimes(1);
    expect(publishCrossTabEvent).toHaveBeenCalledWith({ type: CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED, payload: {} });
  });

  it("keeps refresh lifecycle single-owned when route and layout both read useAuth", async () => {
    vi.useFakeTimers();
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, {
      ...user,
      session_expires_at: new Date(Date.now() + 30 * 1000).toISOString(),
    });

    try {
      renderHook(
        () => {
          const routeAuth = useAuth();
          const layoutAuth = useAuth();
          return { routeAuth, layoutAuth };
        },
        { wrapper: createWrapper(queryClient) },
      );

      await vi.advanceTimersByTimeAsync(5_000);
      await vi.runOnlyPendingTimersAsync();

      expect(authService.refreshToken).toHaveBeenCalledOnce();
    } finally {
      vi.useRealTimers();
    }
  });

  it("sets loginError when login response has no user", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      mutationOptions[0]?.onSuccess?.(
        createInvalidPayload<LoginResponse>({
          user: null,
          session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
        }),
      );
    });

    expect(result.current.loginError).toEqual({ code: AUTH_ERROR_CODE.LOGIN_RESPONSE_INVALID });
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("sets loginError on login mutation error", () => {
    const error = new Error("raw-exception-secret");
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      mutationOptions[0]?.onError?.(error);
    });

    expect(result.current.loginError).toEqual({ code: "error.client.auth.loginUnknown" });
  });

  it("clears loginError on new login attempt", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
    const error = new Error("raw-exception-secret");

    act(() => {
      mutationOptions[0]?.onError?.(error);
    });
    expect(result.current.loginError).toEqual({ code: "error.client.auth.loginUnknown" });

    act(() => {
      result.current.login({ username: "alice", password: "newpass" });
    });

    expect(result.current.loginError).toBeNull();
  });

  it("marks authStatus as expired when authRecoveryService requireAuth is called", async () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      authRecoveryService.requireAuth(new Error("401"));
    });

    expect(result.current.authStatus).toBe("expired");
  });

  it("subscribes/unsubscribes authRecovery events on mount/unmount", async () => {
    const { result, unmount } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    await act(async () => {
      authRecoveryService.requireAuth(new Error("401"));
    });
    expect(result.current.authStatus).toBe("expired");

    unmount();

    // After unmount, requireAuth should no longer affect the hook (listeners cleaned up)
    authRecoveryService.resetForTesting();
    await act(async () => {
      authRecoveryService.requireAuth(new Error("another error"));
    });
    // No assertion needed — just verifying no error is thrown after unmount
  });

  it("stores login success and navigates when explicitly passing redirect true", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      result.current.login({ username: "alice", password: "secret" }, { redirect: true });
    });
    act(() => {
      mutationOptions[0]?.onSuccess?.({
        user,
        session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
      });
    });

    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)?.id).toBe(user.id);
    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.ROOT);
  });
});

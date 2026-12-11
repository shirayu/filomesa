import { QueryClient } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_STATUS } from "@/types/api/contracts.gen";
import type { RefreshTokenResponse, UserResponse } from "@/types/api/types.gen";
import { useTokenRefresh } from "./useTokenRefresh";

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    getCurrentUser: vi.fn(),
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

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

describe("useTokenRefresh", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    authRecoveryService.resetForTesting();
    vi.useFakeTimers();
    vi.stubGlobal(
      "requestIdleCallback",
      vi.fn((callback: IdleRequestCallback) => {
        callback({ didTimeout: false, timeRemaining: () => 0 });
        return 1;
      }),
    );
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("shares an in-flight scheduled refresh with reactive auth recovery", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    const refresh = createDeferred<RefreshTokenResponse>();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockReturnValue(refresh.promise);

    renderHook(() =>
      useTokenRefresh({
        authStatus: AUTH_STATUS.AUTHENTICATED,
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.advanceTimersByTimeAsync(0);
    expect(authService.refreshToken).toHaveBeenCalledOnce();

    const recoveryPromise = authRecoveryService.recover(queryClient);
    await Promise.resolve();

    expect(authService.refreshToken).toHaveBeenCalledOnce();

    refresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });
    await expect(recoveryPromise).resolves.toEqual({ status: "recovered" });
  });

  it("keeps scheduled refresh single-owned across multiple mounted hook instances", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    renderHook(() =>
      useTokenRefresh({
        authStatus: AUTH_STATUS.AUTHENTICATED,
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.advanceTimersByTimeAsync(0);
    expect(authService.refreshToken).toHaveBeenCalledOnce();

    renderHook(() =>
      useTokenRefresh({
        authStatus: AUTH_STATUS.AUTHENTICATED,
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.advanceTimersByTimeAsync(0);

    expect(authService.refreshToken).toHaveBeenCalledOnce();
  });

  it("keeps the session active when scheduled refresh loses a cross-tab rotation race but the shared cookie is valid", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    const refreshedUser: UserResponse = {
      ...user,
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    };
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockResolvedValue(refreshedUser);

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.runOnlyPendingTimersAsync();
    await vi.advanceTimersByTimeAsync(150);

    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)).toEqual(refreshedUser);
  });

  it("requires auth when scheduled refresh and cross-tab verification both fail with auth errors", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.runOnlyPendingTimersAsync();
    await vi.advanceTimersByTimeAsync(150);

    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
    expect(authRequiredListener).toHaveBeenCalledTimes(1);
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)).toEqual(user);
  });

  it("does not verify current user after transient scheduled refresh failure", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 500 });

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.runOnlyPendingTimersAsync();

    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)).toEqual(user);

    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    await vi.advanceTimersByTimeAsync(10_000);

    expect(authService.refreshToken).toHaveBeenCalledTimes(2);
  });

  it("does not schedule refresh if session_expires_at is invalid", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = {
      ...createUser(),
      session_expires_at: "invalid-date",
    };
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.runOnlyPendingTimersAsync();
    expect(authService.refreshToken).not.toHaveBeenCalled();
  });

  it("keeps later scheduled refreshes active after an early attempt sees a renewed token", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    renderHook(() =>
      useTokenRefresh({
        authStatus: AUTH_STATUS.AUTHENTICATED,
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    queryClient.setQueryData<UserResponse>(CACHE_KEYS.AUTH_USER, {
      ...user,
      session_expires_at: new Date(Date.now() + 150 * 1000).toISOString(),
    });

    await vi.advanceTimersByTimeAsync(0);
    expect(authService.refreshToken).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(31_000);
    await Promise.resolve();
    await Promise.resolve();

    expect(authService.refreshToken).toHaveBeenCalledOnce();
  });

  it("keeps a new session refresh scheduled when an old recovery resolves stale", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const oldUser = createUser();
    const newUser: UserResponse = {
      ...oldUser,
      session_expires_at: new Date(Date.now() + 150 * 1000).toISOString(),
    };
    const oldRefresh = createDeferred<RefreshTokenResponse>();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, oldUser);
    vi.mocked(authService.refreshToken).mockReturnValue(oldRefresh.promise);

    const { rerender } = renderHook(
      ({ authStatus }: { authStatus: "authenticated" | "expired" }) =>
        useTokenRefresh({
          authStatus,
          locationPathname: "/dashboard",
          queryClient,
        }),
      { initialProps: { authStatus: "authenticated" } },
    );

    await vi.advanceTimersByTimeAsync(0);
    expect(authService.refreshToken).toHaveBeenCalledOnce();

    authRecoveryService.advanceGeneration();
    rerender({ authStatus: "expired" });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, newUser);
    rerender({ authStatus: "authenticated" });

    oldRefresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });
    await Promise.resolve();
    await Promise.resolve();

    await vi.advanceTimersByTimeAsync(31_000);

    expect(authService.refreshToken).toHaveBeenCalledTimes(2);
  });

  it("does not schedule refresh from the fallback idle timer after unmount", async () => {
    vi.unstubAllGlobals();
    vi.stubGlobal("requestIdleCallback", undefined);
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);

    const { unmount } = renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    unmount();
    await vi.advanceTimersByTimeAsync(5_000);
    await vi.runOnlyPendingTimersAsync();

    expect(authService.refreshToken).not.toHaveBeenCalled();
  });

  it("does not refresh from idle, visibility, or online while auth is expired", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);

    renderHook(() =>
      useTokenRefresh({
        authStatus: "expired",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    document.dispatchEvent(new Event("visibilitychange"));
    window.dispatchEvent(new Event("online"));
    await vi.runOnlyPendingTimersAsync();

    expect(authService.refreshToken).not.toHaveBeenCalled();
  });

  it("cancels pending retry when auth becomes expired", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({ status: 500 });

    const { rerender } = renderHook(
      ({ authStatus }: { authStatus: "authenticated" | "expired" }) =>
        useTokenRefresh({
          authStatus,
          locationPathname: "/dashboard",
          queryClient,
        }),
      { initialProps: { authStatus: "authenticated" } },
    );

    await vi.runOnlyPendingTimersAsync();
    expect(authService.refreshToken).toHaveBeenCalledOnce();

    rerender({ authStatus: "expired" });
    vi.mocked(authService.refreshToken).mockResolvedValueOnce({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });
    await vi.advanceTimersByTimeAsync(10_000);
    document.dispatchEvent(new Event("visibilitychange"));
    window.dispatchEvent(new Event("online"));
    await vi.runOnlyPendingTimersAsync();

    expect(authService.refreshToken).toHaveBeenCalledOnce();
  });

  it("does not refresh on the login route", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/login",
        queryClient,
      }),
    );

    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    document.dispatchEvent(new Event("visibilitychange"));
    window.dispatchEvent(new Event("online"));
    await vi.runOnlyPendingTimersAsync();

    expect(authService.refreshToken).not.toHaveBeenCalled();
  });

  it("stops refreshing after tokenMissing when /me reports an unchanged expiry", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = { ...createUser(), session_expires_at: new Date(Date.now() + 150_000).toISOString() };
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({
      detail: null,
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: "error.auth.tokenMissing",
      category: "auth",
      status: 401,
    });
    vi.mocked(authService.getCurrentUser).mockResolvedValue({ ...user });

    renderHook(() =>
      useTokenRefresh({
        authStatus: AUTH_STATUS.AUTHENTICATED,
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.advanceTimersByTimeAsync(155_000);

    expect(authService.refreshToken).toHaveBeenCalledOnce();
  });
});

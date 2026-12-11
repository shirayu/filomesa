import { QueryClient } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_STATUS } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";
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

describe("useTokenRefresh retry and cadence", () => {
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

  it("handles visibilitychange and online events to retry token refresh when scheduled retry timer is active", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({ status: 500 });

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.runOnlyPendingTimersAsync();
    expect(authService.refreshToken).toHaveBeenCalledTimes(1);

    vi.mocked(authService.refreshToken).mockResolvedValueOnce({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");

    document.dispatchEvent(new Event("visibilitychange"));

    await vi.advanceTimersByTimeAsync(100);
    expect(authService.refreshToken).toHaveBeenCalledTimes(2);
  });

  it("triggers attemptRefresh immediately on online event if retry timer is active", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({ status: 500 });

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.runOnlyPendingTimersAsync();
    expect(authService.refreshToken).toHaveBeenCalledTimes(1);

    vi.mocked(authService.refreshToken).mockResolvedValueOnce({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    window.dispatchEvent(new Event("online"));

    await vi.advanceTimersByTimeAsync(100);
    expect(authService.refreshToken).toHaveBeenCalledTimes(2);
  });

  it("promotes CSRF missing errors to definite-auth after exceeding MAX_CSRF_MISSING_RETRIES", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const user = createUser();
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);

    const csrfError = {
      detail: "csrf token missing",
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: "error.auth.csrfTokenMissing",
      category: "auth",
      status: 403,
      workflow_error_policy: null,
    };

    vi.mocked(authService.refreshToken).mockRejectedValue(csrfError);

    renderHook(() =>
      useTokenRefresh({
        authStatus: "authenticated",
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.runOnlyPendingTimersAsync();
    expect(authRequiredListener).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(10_000);
    await vi.advanceTimersByTimeAsync(30_000);
    await vi.advanceTimersByTimeAsync(60_000);

    expect(authRequiredListener).toHaveBeenCalledOnce();
  });

  it("refreshes every 30 seconds when each refreshed session lasts 150 seconds", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const startedAt = Date.now();
    const refreshOffsetsSeconds: number[] = [];
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, {
      ...createUser(),
      session_expires_at: new Date(startedAt + 150_000).toISOString(),
    });
    vi.mocked(authService.refreshToken).mockImplementation(async () => {
      refreshOffsetsSeconds.push((Date.now() - startedAt) / 1000);
      return { session_expires_at: new Date(Date.now() + 150_000).toISOString() };
    });

    renderHook(() =>
      useTokenRefresh({
        authStatus: AUTH_STATUS.AUTHENTICATED,
        locationPathname: "/dashboard",
        queryClient,
      }),
    );

    await vi.advanceTimersByTimeAsync(185_000);

    expect(refreshOffsetsSeconds).toEqual([30, 60, 90, 120, 150, 180]);
  });
});

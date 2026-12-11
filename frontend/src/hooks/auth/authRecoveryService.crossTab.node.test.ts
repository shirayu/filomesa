import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import {
  REFRESH_LOCK_FALLBACK_BACKOFF_MAX_MS,
  REFRESH_LOCK_FALLBACK_BACKOFF_MIN_MS,
} from "@/hooks/auth/authRefreshBackoff";
import { authService } from "@/hooks/auth/authService";
import { refreshLockService } from "@/hooks/auth/refreshLockService";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import type { UserResponse } from "@/types/api/types.gen";

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    getCurrentUser: vi.fn(),
  },
}));

vi.mock("@/hooks/auth/refreshLockService", () => ({
  refreshLockService: {
    runExclusive: vi.fn((callback: (context: { acquired: boolean; acquiredAfterWait: boolean }) => unknown) =>
      callback({ acquired: true, acquiredAfterWait: false }),
    ),
  },
}));

const user: UserResponse = {
  id: buildUserId("user-1"),
  username: "test-user",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};

const abortError = () => new DOMException("The operation timed out.", "AbortError");

const createDeferred = <T>() => {
  let resolve!: (value: T | PromiseLike<T>) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

describe("authRecoveryService cross-tab recovery", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  it("recovers without requiring auth when another tab refreshed the shared cookie after refresh failed", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const authRequiredListener = vi.fn();
    const authRecoveredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const refreshedUser: UserResponse = {
      ...user,
      session_expires_at: new Date(Date.now() + 900 * 1000).toISOString(),
    };
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockResolvedValue(refreshedUser);

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);

    await expect(recovery).resolves.toEqual({ status: "recovered" });
    expect(authService.getCurrentUser).toHaveBeenCalledWith(expect.objectContaining({ timeoutMs: 3_000 }));
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(authRecoveredListener).toHaveBeenCalledOnce();
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)).toEqual(refreshedUser);
  });

  it("verifies /me instead of rotating refresh again after waiting for the refresh lock", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const refreshedUser: UserResponse = {
      ...user,
      session_expires_at: new Date(Date.now() + 900 * 1000).toISOString(),
    };
    vi.mocked(refreshLockService.runExclusive).mockImplementationOnce((callback) =>
      callback({ acquired: true, acquiredAfterWait: true }),
    );
    vi.mocked(authService.getCurrentUser).mockResolvedValue(refreshedUser);

    const recovery = authRecoveryService.recover(queryClient);

    await expect(recovery).resolves.toEqual({ status: "recovered" });
    expect(authService.refreshToken).not.toHaveBeenCalled();
    expect(authService.getCurrentUser).toHaveBeenCalledWith(expect.objectContaining({ timeoutMs: 3_000 }));
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)).toEqual(refreshedUser);
  });

  it.each([
    { random: 0, expectedBackoffMs: 50 },
    { random: 0.999999, expectedBackoffMs: 250 },
  ])(
    "backs off within the named lock-wait bounds before a non-cooperative refresh ($expectedBackoffMs ms)",
    async ({ random, expectedBackoffMs }) => {
      vi.useFakeTimers();
      vi.spyOn(Math, "random").mockReturnValue(random);
      const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
      queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
      vi.mocked(refreshLockService.runExclusive).mockImplementationOnce((callback) =>
        callback({ acquired: true, acquiredAfterWait: true }),
      );
      vi.mocked(authService.getCurrentUser).mockRejectedValueOnce({ status: 503 });
      vi.mocked(authService.refreshToken).mockResolvedValue({
        session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
      });

      const recovery = authRecoveryService.recover(queryClient);
      await Promise.resolve();
      await Promise.resolve();

      expect(authService.getCurrentUser).toHaveBeenCalledOnce();
      expect(authService.refreshToken).not.toHaveBeenCalled();
      expect(Number(REFRESH_LOCK_FALLBACK_BACKOFF_MIN_MS)).toBe(50);
      expect(Number(REFRESH_LOCK_FALLBACK_BACKOFF_MAX_MS)).toBe(250);

      await vi.advanceTimersByTimeAsync(expectedBackoffMs - 1);
      expect(authService.refreshToken).not.toHaveBeenCalled();

      await vi.advanceTimersByTimeAsync(1);
      await expect(recovery).resolves.toEqual({ status: "recovered" });
      expect(authService.refreshToken).toHaveBeenCalledOnce();
    },
  );

  it("returns stale and skips refresh when the session generation changes during lock fallback backoff", async () => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0);
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const authRequiredListener = vi.fn();
    const authRecoveredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(refreshLockService.runExclusive).mockImplementationOnce((callback) =>
      callback({ acquired: true, acquiredAfterWait: true }),
    );
    vi.mocked(authService.getCurrentUser).mockRejectedValueOnce({ status: 503 });
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await Promise.resolve();
    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
    expect(vi.getTimerCount()).toBeGreaterThanOrEqual(1);

    authRecoveryService.advanceGeneration();

    await expect(recovery).resolves.toEqual({ status: "stale" });
    expect(authService.refreshToken).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(authRecoveredListener).not.toHaveBeenCalled();
  });

  it("discards a deferred fallback /me result after the session generation changes", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const refreshedUser: UserResponse = {
      ...user,
      session_expires_at: new Date(Date.now() + 900 * 1000).toISOString(),
    };
    const currentUser = createDeferred<UserResponse>();
    const authRequiredListener = vi.fn();
    const authRecoveredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockReturnValueOnce(currentUser.promise);

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);
    expect(authService.getCurrentUser).toHaveBeenCalledOnce();

    authRecoveryService.advanceGeneration();
    currentUser.resolve(refreshedUser);

    await expect(recovery).resolves.toEqual({ status: "stale" });
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(authRecoveredListener).not.toHaveBeenCalled();
  });

  it("keeps fallback verification in flight for concurrent recover calls", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const refreshedUser: UserResponse = {
      ...user,
      session_expires_at: new Date(Date.now() + 900 * 1000).toISOString(),
    };
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockResolvedValue(refreshedUser);

    const firstRecovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await Promise.resolve();
    await Promise.resolve();
    expect(vi.getTimerCount()).toBeGreaterThanOrEqual(1);
    const secondRecovery = authRecoveryService.recover(queryClient);

    await vi.advanceTimersByTimeAsync(150);

    await expect(Promise.all([firstRecovery, secondRecovery])).resolves.toEqual([
      { status: "recovered" },
      { status: "recovered" },
    ]);
    expect(authService.refreshToken).toHaveBeenCalledOnce();
    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
  });

  it("treats refresh timeout as transient and releases the in-flight recovery", async () => {
    const queryClient = new QueryClient();
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken)
      .mockRejectedValueOnce(abortError())
      .mockResolvedValueOnce({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: expect.any(DOMException),
    });
    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({ status: "recovered" });

    expect(authService.refreshToken).toHaveBeenCalledTimes(2);
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(authRequiredListener).not.toHaveBeenCalled();
  });

  it("treats a refresh timeout as transient and does not run cross-tab verification", async () => {
    const queryClient = new QueryClient();
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue(abortError());

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: expect.any(DOMException),
    });

    expect(authService.refreshToken).toHaveBeenCalledOnce();
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(authRequiredListener).not.toHaveBeenCalled();
  });

  it("treats cross-tab verification timeout as transient", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockRejectedValue(abortError());

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);

    await expect(recovery).resolves.toEqual({
      status: "transient-failed",
      error: expect.any(DOMException),
    });
    expect(authService.getCurrentUser).toHaveBeenCalledWith(expect.objectContaining({ timeoutMs: 3_000 }));
    expect(authRequiredListener).not.toHaveBeenCalled();
  });

  it("notifies auth required when refresh and cross-tab verification both fail with auth errors", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const authRequiredListener = vi.fn();
    const authRecoveredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);

    await expect(recovery).resolves.toEqual({ status: "auth-required" });
    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
    expect(authRequiredListener).toHaveBeenCalledTimes(1);
    expect(authRecoveredListener).not.toHaveBeenCalled();
  });

  it("does not verify current user or notify auth required after transient refresh failure", async () => {
    const queryClient = new QueryClient();
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 500 });

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: { status: 500 },
    });

    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(authRequiredListener).not.toHaveBeenCalled();
  });

  it("notifies subscribers when recovery succeeds and supports unsubscribe", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const listener = vi.fn();
    const unsubscribe = authRecoveryService.subscribeAuthRecovered(listener);
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({ status: "recovered" });
    expect(listener).toHaveBeenCalledTimes(1);

    unsubscribe();
    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({ status: "recovered" });
    expect(listener).toHaveBeenCalledTimes(1);
  });
});

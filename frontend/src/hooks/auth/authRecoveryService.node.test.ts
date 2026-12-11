import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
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

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

describe("authRecoveryService", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("clears auth recovery listeners and state when resetting test state", () => {
    const authRequiredListener = vi.fn();
    const authRecoveredListener = vi.fn();
    const authSessionGenerationListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    authRecoveryService.subscribeAuthSessionGeneration(authSessionGenerationListener);
    authRecoveryService.requireAuth(new Error("expired"));

    authRecoveryService.resetForTesting();
    authRecoveryService.requireAuth(new Error("expired after reset"));
    authRecoveryService.advanceGeneration();

    expect(authRequiredListener).toHaveBeenCalledTimes(1);
    expect(authRecoveredListener).not.toHaveBeenCalled();
    expect(authSessionGenerationListener).toHaveBeenCalledTimes(1);
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
  });

  it("publishes every auth session generation change even while the required marker stays null", () => {
    const initialGeneration = authRecoveryService.getAuthSessionGenerationSnapshot();
    const observedGenerations: Array<typeof initialGeneration> = [];
    const unsubscribe = authRecoveryService.subscribeAuthSessionGeneration(() => {
      observedGenerations.push(authRecoveryService.getAuthSessionGenerationSnapshot());
    });

    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
    authRecoveryService.advanceGeneration();
    authRecoveryService.advanceGeneration();

    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
    expect(observedGenerations).toHaveLength(2);
    expect(observedGenerations[0]).not.toBe(initialGeneration);
    expect(observedGenerations[1]).not.toBe(observedGenerations[0]);

    unsubscribe();
    authRecoveryService.advanceGeneration();
    expect(observedGenerations).toHaveLength(2);
  });

  it("keeps auth-required state until a generation advance or recovery clears it", () => {
    const error = new Error("expired");

    authRecoveryService.requireAuth(error);

    expect(authRecoveryService.getAuthRequiredSnapshot()).toEqual({ error });

    authRecoveryService.advanceGeneration();

    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
  });

  it("notifies marker subscribers on set and clear transitions and skips no-op clears", () => {
    const observedSnapshots: Array<{ error: unknown } | null> = [];
    const markerListener = vi.fn(() => {
      observedSnapshots.push(authRecoveryService.getAuthRequiredSnapshot());
    });
    const unsubscribe = authRecoveryService.subscribeAuthRequiredMarker(markerListener);
    const error = new Error("expired");

    authRecoveryService.requireAuth(error);
    expect(observedSnapshots.at(-1)).toEqual({ error });

    authRecoveryService.clearAuthRequired();
    expect(observedSnapshots.at(-1)).toBeNull();
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();

    markerListener.mockClear();
    authRecoveryService.clearAuthRequired();
    expect(markerListener).not.toHaveBeenCalled();

    authRecoveryService.advanceGeneration();
    expect(markerListener).not.toHaveBeenCalled();

    unsubscribe();
    authRecoveryService.requireAuth(new Error("after unsubscribe"));
    expect(markerListener).not.toHaveBeenCalled();
  });

  it("notifies marker subscribers when a generation advance clears the marker", () => {
    const markerListener = vi.fn();
    authRecoveryService.requireAuth(new Error("expired"));
    authRecoveryService.subscribeAuthRequiredMarker(markerListener);

    authRecoveryService.advanceGeneration();

    expect(markerListener).toHaveBeenCalledTimes(1);
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
  });

  it("creates isolated marker state per factory instance", async () => {
    const { createAuthRecoveryService } = await import("@/hooks/auth/authRecoveryService");
    const isolated = createAuthRecoveryService();

    isolated.requireAuth(new Error("isolated"));

    expect(isolated.getAuthRequiredSnapshot()).not.toBeNull();
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
  });

  it("shares one refresh promise across concurrent recover calls", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    const [first, second] = await Promise.all([
      authRecoveryService.recover(queryClient),
      authRecoveryService.recover(queryClient),
    ]);

    expect(first).toEqual({ status: "recovered" });
    expect(second).toEqual({ status: "recovered" });
    expect(authService.refreshToken).toHaveBeenCalledTimes(1);
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)?.session_expires_at).not.toBe(
      user.session_expires_at,
    );
  });

  it("returns a recovered status when recovery refreshes an existing cached user", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({ status: "recovered" });
  });

  it("returns auth-required and notifies once for cached-user definite auth failures", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);

    await expect(recovery).resolves.toEqual({ status: "auth-required" });
    expect(authRequiredListener).toHaveBeenCalledTimes(1);
  });

  it("loads the current user when refresh succeeds with no cached user", async () => {
    const queryClient = new QueryClient();
    const refreshedUser = {
      ...user,
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    };
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });
    vi.mocked(authService.getCurrentUser).mockResolvedValue(refreshedUser);

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({ status: "recovered" });
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)).toEqual(refreshedUser);
    expect(authRequiredListener).not.toHaveBeenCalled();
  });

  it.each([
    { name: "definite auth", error: { status: 401 }, expected: { status: "cache-missing" } },
    { name: "transient", error: { status: 503 }, expected: { status: "transient-failed" } },
  ] as const)(
    "does not mutate marker, cache, or listeners for direct /me $name failures",
    async ({ error, expected }) => {
      const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
      const authRequiredListener = vi.fn();
      const authRecoveredListener = vi.fn();
      authRecoveryService.subscribeAuthRequired(authRequiredListener);
      authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
      queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
      vi.mocked(authService.getCurrentUser).mockRejectedValue(error);

      await expect(authRecoveryService.verifyCurrentUser(queryClient)).resolves.toEqual(
        expected.status === "cache-missing" ? expected : { ...expected, error },
      );

      expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
      expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
      expect(authRequiredListener).not.toHaveBeenCalled();
      expect(authRecoveredListener).not.toHaveBeenCalled();
    },
  );

  it("discards direct /me verification when the session generation changes before /me responds", async () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const identity = createDeferred<UserResponse>();
    const authRequiredListener = vi.fn();
    const authRecoveredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.getCurrentUser).mockReturnValue(identity.promise);

    const verification = authRecoveryService.verifyCurrentUser(queryClient);
    await Promise.resolve();

    authRecoveryService.advanceGeneration();
    identity.resolve({ ...user, username: "stale-response-user" });

    await expect(verification).resolves.toEqual({ status: "stale" });
    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(authRecoveredListener).not.toHaveBeenCalled();
  });

  it("ignores an in-flight refresh result after the session generation advances", async () => {
    const queryClient = new QueryClient();
    const refresh = createDeferred<{ session_expires_at: string }>();
    const authRecoveredListener = vi.fn();
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockReturnValue(refresh.promise);

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();

    authRecoveryService.advanceGeneration();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, null);
    refresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });

    await expect(recovery).resolves.toEqual({ status: "stale" });
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeNull();
    expect(authRecoveredListener).not.toHaveBeenCalled();
  });

  it("aborts the in-flight refresh request when the session generation advances", async () => {
    const queryClient = new QueryClient();
    const refresh = createDeferred<{ session_expires_at: string }>();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockReturnValue(refresh.promise);

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();

    const refreshOptions = vi.mocked(authService.refreshToken).mock.calls[0]?.[0];
    if (refreshOptions === undefined) {
      throw new Error("Expected refresh options");
    }
    expect(refreshOptions.signal?.aborted).toBe(false);

    authRecoveryService.advanceGeneration();
    expect(refreshOptions.signal?.aborted).toBe(true);
    refresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });

    await expect(recovery).resolves.toEqual({ status: "stale" });
  });

  it("ignores cross-tab verification user data after the session generation advances", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    const authRequiredListener = vi.fn();
    const authRecoveredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    authRecoveryService.subscribeAuthRecovered(authRecoveredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockResolvedValue({
      ...user,
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });

    const recovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    authRecoveryService.advanceGeneration();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, null);
    await vi.advanceTimersByTimeAsync(150);

    await expect(recovery).resolves.toEqual({ status: "stale" });
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeNull();
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(authRecoveredListener).not.toHaveBeenCalled();
  });

  it("returns transient-failed without auth-required notification for transient refresh failures", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 503 });

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: { status: 503 },
    });
    expect(authRequiredListener).not.toHaveBeenCalled();
  });

  it("owns auth-required notification when bounded CSRF missing recovery is exhausted", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    const csrfError = {
      detail: "csrf token missing",
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: "error.auth.csrfTokenMissing",
      category: "auth",
      status: 403,
      workflow_error_policy: null,
    };
    vi.mocked(authService.refreshToken).mockRejectedValue(csrfError);

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: csrfError,
    });
    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: csrfError,
    });
    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: csrfError,
    });

    const firstRecovery = authRecoveryService.recover(queryClient);
    const secondRecovery = authRecoveryService.recover(queryClient);

    await expect(Promise.all([firstRecovery, secondRecovery])).resolves.toEqual([
      { status: "auth-required" },
      { status: "auth-required" },
    ]);
    expect(authRequiredListener).toHaveBeenCalledTimes(1);
  });

  it("resets bounded CSRF missing recovery after successful recovery", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const csrfError = {
      detail: "csrf token missing",
      error_id: "22222222-2222-4222-8222-222222222222",
      error_code: "error.auth.csrfTokenMissing",
      category: "auth",
      status: 403,
      workflow_error_policy: null,
    };
    vi.mocked(authService.refreshToken)
      .mockRejectedValueOnce(csrfError)
      .mockRejectedValueOnce(csrfError)
      .mockRejectedValueOnce(csrfError)
      .mockResolvedValueOnce({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() })
      .mockRejectedValueOnce(csrfError);

    await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "transient-failed" });
    await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "transient-failed" });
    await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "transient-failed" });
    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({ status: "recovered" });
    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: csrfError,
    });
  });

  it("resets bounded CSRF missing recovery when the session generation advances", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const csrfError = {
      detail: "csrf token missing",
      error_id: "33333333-3333-4333-8333-333333333333",
      error_code: "error.auth.csrfTokenMissing",
      category: "auth",
      status: 403,
      workflow_error_policy: null,
    };
    vi.mocked(authService.refreshToken).mockRejectedValue(csrfError);

    await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "transient-failed" });
    await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "transient-failed" });
    await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "transient-failed" });

    authRecoveryService.advanceGeneration();

    await expect(authRecoveryService.recover(queryClient)).resolves.toEqual({
      status: "transient-failed",
      error: csrfError,
    });
  });

  it("notifies subscribers on definite auth failure and supports unsubscribe", async () => {
    vi.useFakeTimers();
    const queryClient = new QueryClient({ defaultOptions: { queries: { gcTime: Number.POSITIVE_INFINITY } } });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const listener = vi.fn();
    const unsubscribe = authRecoveryService.subscribeAuthRequired(listener);
    vi.mocked(authService.refreshToken).mockRejectedValue({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockRejectedValue({ status: 401 });

    const firstRecovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);

    await expect(firstRecovery).resolves.toEqual({ status: "auth-required" });
    expect(listener).toHaveBeenCalledTimes(1);

    unsubscribe();
    const secondRecovery = authRecoveryService.recover(queryClient);
    await Promise.resolve();
    await vi.advanceTimersByTimeAsync(150);

    await expect(secondRecovery).resolves.toEqual({ status: "auth-required" });
    expect(listener).toHaveBeenCalledTimes(1);
  });
});

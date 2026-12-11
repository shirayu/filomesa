import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import type { AuthRecoveryService } from "@/hooks/auth/authRecoveryService";
import { createAuthRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { type AuthRecoveryPolicy, recoverAuthThenRetry } from "./authRecovery";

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

const createService = (): AuthRecoveryService => ({
  advanceGeneration: vi.fn(),
  canRecover: vi.fn(() => true),
  setRecoveryEnabled: vi.fn(),
  requireAuth: vi.fn(),
  clearAuthRequired: vi.fn(),
  subscribeAuthRequired: vi.fn(),
  subscribeAuthRecovered: vi.fn(),
  subscribeAuthRequiredMarker: vi.fn(),
  subscribeAuthSessionGeneration: vi.fn(),
  getAuthRequiredSnapshot: vi.fn(() => null),
  getAuthSessionGenerationSnapshot: vi.fn(),
  verifyCurrentUser: vi.fn(),
  refresh: vi.fn(),
  recover: vi.fn(),
  resetForTesting: vi.fn(),
});

const createDeferred = <T>() => {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return { promise, resolve, reject };
};

describe("recoverAuthThenRetry", () => {
  let queryClient: QueryClient;
  let authRecoveryService: AuthRecoveryService;

  beforeEach(() => {
    queryClient = new QueryClient();
    authRecoveryService = createService();
  });

  it.each([
    {
      mode: "disabled",
      recovery: { status: "recovered" },
      expectedRequestCalls: 1,
      expectedRecoveryCalls: 0,
      expectedResult: "original-error",
    },
    {
      mode: "authenticated-only",
      recovery: { status: "recovered" },
      expectedRequestCalls: 2,
      expectedRecoveryCalls: 1,
      expectedResult: "retried-result",
    },
    {
      mode: "authenticated-only",
      recovery: { status: "auth-required" },
      expectedRequestCalls: 1,
      expectedRecoveryCalls: 1,
      expectedResult: "original-error",
    },
    {
      mode: "authenticated-only",
      recovery: { status: "cache-missing" },
      expectedRequestCalls: 1,
      expectedRecoveryCalls: 1,
      expectedResult: "original-error",
    },
    {
      mode: "authenticated-only",
      recovery: { status: "transient-failed", error: new Error("temporary") },
      expectedRequestCalls: 1,
      expectedRecoveryCalls: 1,
      expectedResult: "original-error",
    },
    {
      mode: "authenticated-only",
      recovery: { status: "stale" },
      expectedRequestCalls: 1,
      expectedRecoveryCalls: 1,
      expectedResult: "original-error",
    },
  ] as const)("applies the $mode policy for $recovery.status", async (scenario) => {
    const originalError = { status: 401, detail: "original-error" };
    const request = vi.fn().mockRejectedValueOnce(originalError).mockResolvedValueOnce("retried-result");
    vi.mocked(authRecoveryService.recover).mockResolvedValue(scenario.recovery);
    const policy: AuthRecoveryPolicy<string> = {
      mode: scenario.mode === "disabled" ? "disabled" : "authenticated-only",
    };

    const result = recoverAuthThenRetry(authRecoveryService, queryClient, request, policy);

    if (scenario.expectedResult === "original-error") {
      await expect(result).rejects.toBe(originalError);
    } else {
      await expect(result).resolves.toBe(scenario.expectedResult);
    }
    expect(request).toHaveBeenCalledTimes(scenario.expectedRequestCalls);
    expect(authRecoveryService.recover).toHaveBeenCalledTimes(scenario.expectedRecoveryCalls);
  });

  it("keeps status-only 403 recovery for authenticated-only requests", async () => {
    const originalError = { status: 403, detail: "forbidden" };
    const request = vi.fn().mockRejectedValueOnce(originalError).mockResolvedValueOnce("retried-result");
    vi.mocked(authRecoveryService.recover).mockResolvedValue({ status: "recovered" });

    await expect(
      recoverAuthThenRetry(authRecoveryService, queryClient, request, { mode: "authenticated-only" }),
    ).resolves.toBe("retried-result");

    expect(request).toHaveBeenCalledTimes(2);
    expect(authRecoveryService.recover).toHaveBeenCalledTimes(1);
  });

  it("does not recover authenticated-only requests when the service disallows recovery", async () => {
    vi.mocked(authRecoveryService.canRecover).mockReturnValue(false);
    const originalError = { status: 401, detail: "original-error" };
    const request = vi.fn().mockRejectedValue(originalError);

    await expect(
      recoverAuthThenRetry(authRecoveryService, queryClient, request, { mode: "authenticated-only" }),
    ).rejects.toBe(originalError);

    expect(request).toHaveBeenCalledTimes(1);
    expect(authRecoveryService.recover).not.toHaveBeenCalled();
  });

  it.each([
    { status: "recovered", resolved: "recovered-value" },
    { status: "cache-missing", resolved: "cache-missing-value" },
    { status: "auth-required", resolved: "auth-required-value" },
    { status: "transient-failed", resolved: "transient-failed-value" },
    { status: "stale", resolved: "stale-value" },
  ] as const)("delegates bootstrap $status to the caller resolver", async (scenario) => {
    const originalError = { status: 401, detail: "bootstrap-error" };
    const request = vi.fn().mockRejectedValue(originalError);
    vi.mocked(authRecoveryService.recover).mockResolvedValue(
      scenario.status === "transient-failed"
        ? { status: scenario.status, error: new Error("temporary") }
        : { status: scenario.status },
    );
    const resolve = vi.fn().mockResolvedValue(scenario.resolved);
    const queryKey = ["auth", "bootstrap"] as const;

    await expect(
      recoverAuthThenRetry(
        authRecoveryService,
        queryClient,
        request,
        {
          mode: "bootstrap-once",
          resolve,
        },
        queryKey,
      ),
    ).resolves.toBe(scenario.resolved);

    expect(resolve).toHaveBeenCalledWith(expect.objectContaining({ status: scenario.status }), originalError);
    expect(request).toHaveBeenCalledTimes(1);
    expect(authRecoveryService.recover).toHaveBeenCalledTimes(1);
  });

  it("shares the initial request, recovery, and resolver for a bootstrap episode", async () => {
    const initialError = { status: 401, detail: "bootstrap-error" };
    const recovery = createDeferred<{ status: "cache-missing" }>();
    const request = vi.fn().mockRejectedValue(initialError);
    vi.mocked(authRecoveryService.recover).mockReturnValue(recovery.promise);
    const resolve = vi.fn().mockResolvedValue(null);
    const policy = { mode: "bootstrap-once" as const, resolve };
    const queryKey = ["auth", "bootstrap"] as const;

    const first = recoverAuthThenRetry(authRecoveryService, queryClient, request, policy, queryKey);
    const second = recoverAuthThenRetry(authRecoveryService, queryClient, request, policy, queryKey);

    await Promise.resolve();
    expect(request).toHaveBeenCalledTimes(1);
    expect(authRecoveryService.recover).toHaveBeenCalledTimes(1);
    expect(resolve).not.toHaveBeenCalled();

    recovery.resolve({ status: "cache-missing" });
    await expect(Promise.all([first, second])).resolves.toEqual([null, null]);
    expect(resolve).toHaveBeenCalledTimes(1);
  });

  it("keeps shared auth recovery alive when one query's transport is aborted", async () => {
    const sharedRecovery = createDeferred<{ status: "recovered" }>();
    vi.mocked(authRecoveryService.recover).mockReturnValue(sharedRecovery.promise);
    const authError = { status: 401, detail: "expired" };
    const firstController = new AbortController();
    const secondController = new AbortController();
    const firstRequest = vi
      .fn()
      .mockRejectedValueOnce(authError)
      .mockImplementationOnce(() =>
        firstController.signal.aborted ? Promise.reject(new DOMException("aborted", "AbortError")) : "first-result",
      );
    const secondRequest = vi.fn().mockRejectedValueOnce(authError).mockResolvedValueOnce("second-result");
    const first = recoverAuthThenRetry(authRecoveryService, queryClient, () => firstRequest(firstController.signal), {
      mode: "authenticated-only",
    });
    const second = recoverAuthThenRetry(
      authRecoveryService,
      queryClient,
      () => secondRequest(secondController.signal),
      { mode: "authenticated-only" },
    );

    await Promise.resolve();
    expect(authRecoveryService.recover).toHaveBeenCalledTimes(2);
    firstController.abort();
    sharedRecovery.resolve({ status: "recovered" });

    await expect(second).resolves.toBe("second-result");
    await expect(first).rejects.toMatchObject({ name: "AbortError" });
    expect(secondRequest).toHaveBeenCalledTimes(2);
  });

  it("starts a new bootstrap episode after terminal completion", async () => {
    const request = vi
      .fn()
      .mockRejectedValueOnce({ status: 401, detail: "first" })
      .mockRejectedValueOnce({ status: 401, detail: "second" });
    vi.mocked(authRecoveryService.recover).mockResolvedValue({ status: "cache-missing" });
    const resolve = vi.fn().mockResolvedValue(null);
    const policy = { mode: "bootstrap-once" as const, resolve };
    const queryKey = ["auth", "bootstrap"] as const;

    await recoverAuthThenRetry(authRecoveryService, queryClient, request, policy, queryKey);
    await recoverAuthThenRetry(authRecoveryService, queryClient, request, policy, queryKey);

    expect(request).toHaveBeenCalledTimes(2);
    expect(authRecoveryService.recover).toHaveBeenCalledTimes(2);
    expect(resolve).toHaveBeenCalledTimes(2);
  });

  it("does not restore cache or publish recovery after a bootstrap becomes stale", async () => {
    const service = createAuthRecoveryService();
    const refresh = createDeferred<{ session_expires_at: string }>();
    const queryClient = new QueryClient();
    const authRecoveredListener = vi.fn();
    const originalError = { status: 401, detail: "bootstrap-error" };
    const request = vi.fn().mockRejectedValue(originalError);
    const resolve = vi.fn((result: { status: string }) => result.status);

    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, {
      id: "cached-user",
      session_expires_at: "before-generation-advance",
    });
    service.subscribeAuthRecovered(authRecoveredListener);
    vi.mocked(authService.refreshToken).mockReturnValue(refresh.promise);

    const episode = recoverAuthThenRetry(service, queryClient, request, { mode: "bootstrap-once", resolve }, [
      "auth",
      "bootstrap",
    ]);
    await vi.waitFor(() => {
      expect(authService.refreshToken).toHaveBeenCalledTimes(1);
    });

    service.advanceGeneration();
    const currentAuthCache = {
      id: "current-session",
      session_expires_at: "after-generation-advance",
    };
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, currentAuthCache);
    refresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });

    await expect(episode).resolves.toBe("stale");
    expect(request).toHaveBeenCalledTimes(1);
    expect(resolve).toHaveBeenCalledTimes(1);
    expect(resolve).toHaveBeenCalledWith({ status: "stale" }, originalError);
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(currentAuthCache);
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(authRecoveredListener).not.toHaveBeenCalled();
  });
});

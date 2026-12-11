import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { exponentialBackoffRetryDelay } from "@/lib/query-client";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import type { UserResponse } from "@/types/api/types.gen";

const mockNavigate = vi.hoisted(() => vi.fn());

vi.mock("react-router", async () => {
  const actual = await vi.importActual<typeof import("react-router")>("react-router");
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    getCurrentUser: vi.fn(),
  },
}));

import { useApiQuery } from "./useApiQuery";

const user: UserResponse = {
  id: buildUserId("user-1"),
  username: "test-user",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};

const featureCacheKey = ["feature-cache", "query"] as const;

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
    <MemoryRouter>
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    </MemoryRouter>
  );
};

const createDeferred = <T,>() => {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return { promise, resolve, reject };
};

describe("useApiQuery", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });
  });

  it("returns data on success", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockResolvedValue("ok");

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["api-query"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toBe("ok");
    expect(queryFn).toHaveBeenCalledTimes(1);
  });

  it("recovers auth errors before refetching through the query function", async () => {
    const queryClient = new QueryClient();
    const clearSpy = vi.spyOn(queryClient, "clear");
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const queryFn = vi.fn().mockRejectedValueOnce({ status: 401 }).mockResolvedValueOnce("ok-after-refresh");

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["auth-error"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toBe("ok-after-refresh");
    expect(queryFn).toHaveBeenCalledTimes(2);
    expect(authService.refreshToken).toHaveBeenCalledTimes(1);
    expect(clearSpy).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("notifies auth required without clearing cache when recovery has a definite auth failure", async () => {
    const queryClient = new QueryClient();
    const clearSpy = vi.spyOn(queryClient, "clear");
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    queryClient.setQueryData(featureCacheKey, "feature-value");
    const authError = {
      detail: "missing token",
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: "error.auth.tokenMissing",
      category: "auth",
      timestamp: "2026-06-16T00:00:00Z",
      workflow_error_policy: null,
    };
    const queryFn = vi.fn().mockRejectedValue(authError);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({
      detail: "expired token",
      error_id: "22222222-2222-4222-8222-222222222222",
      error_code: "error.auth.tokenExpired",
      category: "auth",
      timestamp: "2026-06-16T00:00:00Z",
      workflow_error_policy: null,
    });
    vi.mocked(authService.getCurrentUser).mockRejectedValueOnce({
      detail: "expired token",
      error_id: "33333333-3333-4333-8333-333333333333",
      error_code: "error.auth.tokenExpired",
      category: "auth",
      timestamp: "2026-06-16T00:00:00Z",
      workflow_error_policy: null,
    });

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["auth-error-code"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(queryFn).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(authError);
    expect(authRequiredListener).toHaveBeenCalledTimes(1);
    expect(clearSpy).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(queryClient.getQueryData(featureCacheKey)).toBe("feature-value");
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("throws the original auth error without refetching when recovery fails transiently", async () => {
    const queryClient = new QueryClient();
    const clearSpy = vi.spyOn(queryClient, "clear");
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    queryClient.setQueryData(featureCacheKey, "feature-value");
    const authError = { status: 401 };
    const queryFn = vi.fn().mockRejectedValue(authError);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({ status: 503 });

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["transient-recovery-failure"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(queryFn).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(authError);
    expect(clearSpy).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(queryClient.getQueryData(featureCacheKey)).toBe("feature-value");
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("does not recover auth errors while auth recovery is disabled", async () => {
    const queryClient = new QueryClient();
    const authError = { status: 401 };
    const queryFn = vi.fn().mockRejectedValue(authError);
    authRecoveryService.setRecoveryEnabled(false);

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["expired-auth-error"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(queryFn).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(authError);
    expect(authService.refreshToken).not.toHaveBeenCalled();
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
  });

  it("shares one recovery refresh across concurrent auth query failures", async () => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const refresh = createDeferred<{ session_expires_at: string }>();
    vi.mocked(authService.refreshToken).mockReturnValue(refresh.promise);
    const firstQueryFn = vi.fn().mockRejectedValueOnce({ status: 401 }).mockResolvedValueOnce("first-ok");
    const secondQueryFn = vi.fn().mockRejectedValueOnce({ status: 401 }).mockResolvedValueOnce("second-ok");

    const first = renderHook(
      () =>
        useApiQuery({
          queryKey: ["concurrent-auth-error", "first"],
          queryFn: firstQueryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );
    const second = renderHook(
      () =>
        useApiQuery({
          queryKey: ["concurrent-auth-error", "second"],
          queryFn: secondQueryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(authService.refreshToken).toHaveBeenCalledTimes(1));
    expect(firstQueryFn).toHaveBeenCalledTimes(1);
    expect(secondQueryFn).toHaveBeenCalledTimes(1);

    refresh.resolve({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });

    await waitFor(() => expect(first.result.current.isSuccess).toBe(true));
    await waitFor(() => expect(second.result.current.isSuccess).toBe(true));
    expect(first.result.current.data).toBe("first-ok");
    expect(second.result.current.data).toBe("second-ok");
    expect(firstQueryFn).toHaveBeenCalledTimes(2);
    expect(secondQueryFn).toHaveBeenCalledTimes(2);
    expect(authService.refreshToken).toHaveBeenCalledTimes(1);
  });

  it("uses the shared exponential backoff retry delay", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockResolvedValue("ok");

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["retry-delay"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    const query = queryClient.getQueryCache().find({ queryKey: ["retry-delay"] });
    expect(query?.options.retryDelay).toBe(exponentialBackoffRetryDelay);
  });

  it("retries once for non-auth errors", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 500 });

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["retry-500"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(queryFn).toHaveBeenCalledTimes(2), { timeout: 3000 });
    await waitFor(() => expect(result.current.isError).toBe(true));
  });

  it("preserves a caller retry override instead of restoring the default retry owner", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 500 });

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["caller-retry-false"],
          queryFn,
          retry: false,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      { wrapper: createWrapper(queryClient) },
    );

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(queryFn).toHaveBeenCalledTimes(1);
  });

  it("does not retry for 404 errors", async () => {
    const queryClient = new QueryClient();
    const queryFn = vi.fn().mockRejectedValue({ status: 404 });

    const { result } = renderHook(
      () =>
        useApiQuery({
          queryKey: ["no-retry-404"],
          queryFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(queryFn).toHaveBeenCalledTimes(1);
  });

  it("requires an explicit failure policy", () => {
    const queryFn = vi.fn().mockResolvedValue("ok");
    // @ts-expect-error failurePolicy is required at the API query boundary
    const options: Parameters<typeof useApiQuery<string>>[0] = { queryKey: ["missing-policy"], queryFn };
    expect(options).toBeDefined();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { NotificationPortAdapter } from "@/features/notifications/NotificationPortAdapter";
import { NotificationProvider } from "@/features/notifications/NotificationProvider";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import i18n from "@/lib/i18n";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_ERROR_CODE } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";
import { buildMutationFailureMeta, useApiMutation } from "./useApiMutation";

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

vi.mock("sonner", () => ({
  toast: {
    error: vi.fn(),
    success: vi.fn(),
    warning: vi.fn(),
    info: vi.fn(),
  },
}));

const user: UserResponse = {
  id: buildUserId("user-1"),
  username: "test-user",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};

const featureCacheKey = ["feature-cache", "mutation"] as const;

const createDeferred = <T,>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: ReactNode }) => (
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
};

describe("useApiMutation", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    authRecoveryService.resetForTesting();
    vi.mocked(authService.refreshToken).mockResolvedValue({
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    });
  });

  it("requires an explicit failure policy", () => {
    const mutationFn = vi.fn().mockResolvedValue("ok");
    // @ts-expect-error A mutation owner must classify its failure side effect.
    const options: Parameters<typeof useApiMutation<string, Error, string>>[0] = { mutationFn };

    expect(options).toEqual({ mutationFn });
  });

  it.each([
    [{ kind: "report", source: "settings", operationMessage: "Save failed", dedupeScope: "settings-save" }, "handled"],
    [{ kind: "handled" }, "handled"],
    [{ kind: "silent" }, "silent"],
  ] as const)("maps %s to fixed bridge metadata", (failurePolicy, notificationPolicy) => {
    expect(buildMutationFailureMeta({ traceOwner: "feature" }, failurePolicy)).toEqual({
      traceOwner: "feature",
      notificationPolicy,
    });
  });

  it("reruns the mutation once when auth recovery succeeds", async () => {
    const queryClient = new QueryClient();
    const clearSpy = vi.spyOn(queryClient, "clear");
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const mutationFn = vi.fn().mockRejectedValueOnce({ status: 401 }).mockResolvedValueOnce("ok-after-refresh");

    const { result } = renderHook(
      () =>
        useApiMutation({
          mutationFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    act(() => {
      result.current.mutate("payload");
    });

    await waitFor(() => expect(result.current.isSuccess).toBe(true));
    expect(result.current.data).toBe("ok-after-refresh");
    expect(mutationFn).toHaveBeenCalledTimes(2);
    expect(authService.refreshToken).toHaveBeenCalledTimes(1);
    expect(clearSpy).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("notifies auth required when mutation recovery has a definite auth failure", async () => {
    const queryClient = new QueryClient();
    const clearSpy = vi.spyOn(queryClient, "clear");
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    queryClient.setQueryData(featureCacheKey, "feature-value");
    const authError = { status: 401 };
    const mutationFn = vi.fn().mockRejectedValue(authError);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({ status: 401 });
    vi.mocked(authService.getCurrentUser).mockRejectedValueOnce({ status: 401 });

    const { result } = renderHook(
      () =>
        useApiMutation({
          mutationFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    act(() => {
      result.current.mutate("payload");
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(mutationFn).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(authError);
    expect(authRequiredListener).toHaveBeenCalledTimes(1);
    expect(clearSpy).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(queryClient.getQueryData(featureCacheKey)).toBe("feature-value");
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("throws the original auth error without rerunning when mutation recovery fails transiently", async () => {
    const queryClient = new QueryClient();
    const clearSpy = vi.spyOn(queryClient, "clear");
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    queryClient.setQueryData(featureCacheKey, "feature-value");
    const authError = { status: 401 };
    const mutationFn = vi.fn().mockRejectedValue(authError);
    vi.mocked(authService.refreshToken).mockRejectedValueOnce({ status: 503 });

    const { result } = renderHook(
      () =>
        useApiMutation({
          mutationFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    act(() => {
      result.current.mutate("payload");
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(mutationFn).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(authError);
    expect(clearSpy).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(queryClient.getQueryData(featureCacheKey)).toBe("feature-value");
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it.each([
    ["401 status", { status: 401 }],
    ["403 status", { status: 403 }],
    ["API_KEY_LIMIT_EXCEEDED", { error_code: AUTH_ERROR_CODE.API_KEY_LIMIT_EXCEEDED, category: "auth" }],
    ["API_KEY_NOT_FOUND", { error_code: AUTH_ERROR_CODE.API_KEY_NOT_FOUND, category: "auth" }],
    ["invalid session", { error_code: AUTH_ERROR_CODE.INVALID_CREDENTIALS, category: "auth" }],
  ] as const)("does not retry a disabled mutation after %s", async (_label, authError) => {
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const authRequiredListener = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequiredListener);
    const successCallback = vi.fn();
    const mutationFn = vi.fn().mockRejectedValue(authError);

    const { result } = renderHook(
      () =>
        useApiMutation({
          mutationFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "disabled" },
          onSuccess: successCallback,
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    act(() => {
      result.current.mutate("payload");
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(mutationFn).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(authError);
    expect(authService.refreshToken).not.toHaveBeenCalled();
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
    expect(authRequiredListener).not.toHaveBeenCalled();
    expect(successCallback).not.toHaveBeenCalled();
  });

  it("does not replay a disabled mutation after its side effect returns an auth status", async () => {
    const queryClient = new QueryClient();
    let sideEffectCount = 0;
    const mutationFn = vi.fn().mockImplementation(async () => {
      sideEffectCount += 1;
      throw { status: 401 };
    });

    const { result } = renderHook(
      () =>
        useApiMutation({
          mutationFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "disabled" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    act(() => {
      result.current.mutate("payload");
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(sideEffectCount).toBe(1);
    expect(mutationFn).toHaveBeenCalledOnce();
    expect(authService.refreshToken).not.toHaveBeenCalled();
  });

  it("does not run auth recovery while auth recovery is disabled", async () => {
    const queryClient = new QueryClient();
    const authError = { status: 401 };
    const mutationFn = vi.fn().mockRejectedValue(authError);
    authRecoveryService.setRecoveryEnabled(false);

    const { result } = renderHook(
      () =>
        useApiMutation({
          mutationFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    act(() => {
      result.current.mutate("payload");
    });

    await waitFor(() => expect(result.current.isError).toBe(true));
    expect(mutationFn).toHaveBeenCalledTimes(1);
    expect(result.current.error).toBe(authError);
    expect(authService.refreshToken).not.toHaveBeenCalled();
    expect(authService.getCurrentUser).not.toHaveBeenCalled();
  });

  it("ignores authenticated mutation completion after the session generation changes", async () => {
    const queryClient = new QueryClient();
    const deferred = createDeferred<string>();
    const onSuccess = vi.fn(() => {
      queryClient.setQueryData(featureCacheKey, "stale-value");
    });
    const onError = vi.fn();
    const onSettled = vi.fn();
    const mutationFn = vi.fn().mockReturnValue(deferred.promise);

    const { result } = renderHook(
      () =>
        useApiMutation({
          mutationFn,
          failurePolicy: { kind: "silent" },
          authRecoveryPolicy: { mode: "authenticated-only" },
          onSuccess,
          onError,
          onSettled,
        }),
      {
        wrapper: createWrapper(queryClient),
      },
    );

    let mutationPromise!: Promise<string>;
    act(() => {
      mutationPromise = result.current.mutateAsync("payload");
    });
    await waitFor(() => expect(mutationFn).toHaveBeenCalledOnce());

    act(() => {
      authRecoveryService.advanceGeneration();
    });
    deferred.resolve("stale-result");

    await expect(mutationPromise).resolves.toBe("stale-result");
    expect(onSuccess).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
    expect(onSettled).not.toHaveBeenCalled();
    expect(queryClient.getQueryData(featureCacheKey)).toBeUndefined();
  });

  describe("mutateAsync onSuccess/onError parity with mutate", () => {
    it("runs the hook-level onSuccess when called via mutateAsync", async () => {
      const queryClient = new QueryClient();
      const mutationFn = vi.fn().mockResolvedValue("ok");
      const onSuccess = vi.fn();

      const { result } = renderHook(
        () =>
          useApiMutation({
            mutationFn,
            failurePolicy: { kind: "silent" },
            authRecoveryPolicy: { mode: "authenticated-only" },
            onSuccess,
          }),
        {
          wrapper: createWrapper(queryClient),
        },
      );

      await act(async () => {
        await result.current.mutateAsync("payload");
      });

      expect(onSuccess).toHaveBeenCalledTimes(1);
      expect(onSuccess).toHaveBeenCalledWith("ok", "payload", undefined, undefined);
    });

    it("invalidates queries registered in onSuccess when called via mutateAsync", async () => {
      const queryClient = new QueryClient();
      const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
      const mutationFn = vi.fn().mockResolvedValue("ok");

      const { result } = renderHook(
        () =>
          useApiMutation({
            mutationFn,
            failurePolicy: { kind: "silent" },
            authRecoveryPolicy: { mode: "authenticated-only" },
            onSuccess: () => {
              void queryClient.invalidateQueries({ queryKey: featureCacheKey });
            },
          }),
        { wrapper: createWrapper(queryClient) },
      );

      await act(async () => {
        await result.current.mutateAsync("payload");
      });

      expect(invalidateSpy).toHaveBeenCalledWith({ queryKey: featureCacheKey });
    });

    it("runs the hook-level onError when called via mutateAsync and rejects", async () => {
      const queryClient = new QueryClient();
      const error = new Error("boom");
      const mutationFn = vi.fn().mockRejectedValue(error);
      const onError = vi.fn();

      const { result } = renderHook(
        () =>
          useApiMutation({
            mutationFn,
            failurePolicy: { kind: "handled" },
            authRecoveryPolicy: { mode: "authenticated-only" },
            onError,
          }),
        {
          wrapper: createWrapper(queryClient),
        },
      );

      await act(async () => {
        await expect(result.current.mutateAsync("payload")).rejects.toThrow("boom");
      });

      expect(onError).toHaveBeenCalledTimes(1);
      expect(onError).toHaveBeenCalledWith(error, "payload", undefined, undefined);
    });

    it("runs both the hook-level and call-site onSuccess when mutateAsync is given its own options", async () => {
      const queryClient = new QueryClient();
      const mutationFn = vi.fn().mockResolvedValue("ok");
      const hookOnSuccess = vi.fn();
      const callSiteOnSuccess = vi.fn();

      const { result } = renderHook(
        () =>
          useApiMutation({
            mutationFn,
            failurePolicy: { kind: "silent" },
            authRecoveryPolicy: { mode: "authenticated-only" },
            onSuccess: hookOnSuccess,
          }),
        {
          wrapper: createWrapper(queryClient),
        },
      );

      await act(async () => {
        await result.current.mutateAsync("payload", { onSuccess: callSiteOnSuccess });
      });

      expect(hookOnSuccess).toHaveBeenCalledTimes(1);
      expect(callSiteOnSuccess).toHaveBeenCalledTimes(1);
    });
  });
});

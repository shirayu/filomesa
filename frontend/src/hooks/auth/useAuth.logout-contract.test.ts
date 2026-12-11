import { type MutationFunctionContext, QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import { clearStorage } from "@/services/storage";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess } from "@/test/utils/test-utils";
import type { LogoutResponse, UserResponse } from "@/types/api/types.gen";
import { AuthProvider, useAuth } from "./useAuth";

const mockNavigate = vi.fn();
const publishCrossTabEvent = vi.hoisted(() => vi.fn());
const tokenRefreshEffects = vi.hoisted(() => ({
  clearAllRefreshTimeouts: vi.fn(),
  resetRefreshRetryCount: vi.fn(),
  scheduleTokenRefresh: vi.fn(),
}));

vi.mock("@/hooks/auth/authService", () => ({
  authService: {
    refreshToken: vi.fn(),
    clearAuth: vi.fn(),
    getCurrentUser: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    logoutAll: vi.fn(),
  },
}));

vi.mock("react-router", () => ({
  useNavigate: () => mockNavigate,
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

vi.mock("@/hooks/auth/useTokenRefresh", () => ({
  useTokenRefresh: () => tokenRefreshEffects,
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: publishCrossTabEvent,
    subscribe: vi.fn(() => () => undefined),
  },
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
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((innerResolve, innerReject) => {
    resolve = innerResolve;
    reject = innerReject;
  });
  return { promise, reject, resolve };
};

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: React.ReactNode }) =>
    React.createElement(
      QueryClientProvider,
      { client: queryClient },
      React.createElement(AuthProvider, null, children),
    );
};

describe("useAuth logout intent contract", () => {
  let queryClient: QueryClient;
  let mutationOptions: Array<{
    mutationFn?: (variables: unknown) => Promise<unknown>;
    onSettled?: (
      data: unknown,
      error: unknown,
      variables: unknown,
      onMutateResult: unknown,
      context: MutationFunctionContext,
    ) => void;
  }>;
  let mutationMutateAsyncs: Array<ReturnType<typeof vi.fn>>;

  beforeEach(() => {
    vi.clearAllMocks();
    publishCrossTabEvent.mockReset();
    clearStorage();
    authRecoveryService.resetForTesting();
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    mutationOptions = [];
    mutationMutateAsyncs = [];
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse, Error>(user));
    vi.mocked(useApiMutation).mockImplementation((options) => {
      mutationOptions.push(options);
      const mutateAsync = vi.fn(() => options.mutationFn?.(undefined));
      mutationMutateAsyncs.push(mutateAsync);
      return createMockMutationResult({ mutateAsync, isPending: false });
    });
  });

  it("runs local cleanup before backend logout and navigates after completion", async () => {
    const callTrace: string[] = [];
    const logoutRequest = createDeferred<LogoutResponse>();
    const advanceGeneration = vi.spyOn(authRecoveryService, "advanceGeneration");
    const setRecoveryEnabled = vi.spyOn(authRecoveryService, "setRecoveryEnabled");
    const cancelQueries = vi.spyOn(queryClient, "cancelQueries");
    vi.mocked(authService.logout).mockReturnValue(logoutRequest.promise);
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
    publishCrossTabEvent.mockImplementation(() => {
      expect(authRecoveryService.canRecover()).toBe(false);
      expect(tokenRefreshEffects.clearAllRefreshTimeouts).toHaveBeenCalledOnce();
      expect(tokenRefreshEffects.resetRefreshRetryCount).toHaveBeenCalledOnce();
      expect(authService.clearAuth).toHaveBeenCalledOnce();
      expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined();
      callTrace.push("cleanup", "publish");
    });
    mutationMutateAsyncs[1]?.mockImplementation(() => {
      const request = mutationOptions[1]?.mutationFn?.(undefined);
      callTrace.push("dispatch");
      return request;
    });
    mockNavigate.mockImplementation(() => {
      callTrace.push("navigation");
    });

    let logoutPromise!: Promise<void>;
    act(() => {
      logoutPromise = result.current.logout();
    });

    await waitFor(() => expect(callTrace).toEqual(["cleanup", "publish", "dispatch"]));
    expect(mockNavigate).not.toHaveBeenCalled();
    logoutRequest.resolve({ message: "Logged out", remaining_active_session_count: 0 });
    await act(async () => {
      await logoutPromise;
    });

    expect(callTrace).toEqual(["cleanup", "publish", "dispatch", "navigation"]);
    expect(authService.logout).toHaveBeenCalledOnce();
    expect(advanceGeneration.mock.invocationCallOrder[0]!).toBeLessThan(cancelQueries.mock.invocationCallOrder[0]!);
    expect(cancelQueries.mock.invocationCallOrder[0]!).toBeLessThan(
      vi.mocked(authService.clearAuth).mock.invocationCallOrder[0]!,
    );
    expect(advanceGeneration.mock.invocationCallOrder[0]!).toBeLessThan(
      setRecoveryEnabled.mock.invocationCallOrder.at(-1)!,
    );
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined();
    expect(publishCrossTabEvent).toHaveBeenCalledWith({
      type: CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT,
      payload: {},
    });
    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.LOGIN);
  });

  it.each(["success", "failure"] as const)(
    "does not roll back or republish local logout after backend %s",
    async (settlement) => {
      const logoutRequest = createDeferred<LogoutResponse>();
      let dispatchedRequest!: Promise<unknown>;
      vi.mocked(authService.logout).mockReturnValue(logoutRequest.promise);
      queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
      const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
      mutationMutateAsyncs[1]?.mockImplementation(() => {
        dispatchedRequest = logoutRequest.promise;
        return dispatchedRequest;
      });

      let logoutPromise!: Promise<void>;
      act(() => {
        logoutPromise = result.current.logout();
      });

      await waitFor(() => expect(dispatchedRequest).toBe(logoutRequest.promise));
      if (settlement === "success") {
        logoutRequest.resolve({ message: "Logged out", remaining_active_session_count: 0 });
        await expect(dispatchedRequest).resolves.toEqual({
          message: "Logged out",
          remaining_active_session_count: 0,
        });
      } else {
        const logoutError = new Error("logout failed");
        logoutRequest.reject(logoutError);
        await expect(dispatchedRequest).rejects.toBe(logoutError);
      }

      await act(async () => {
        await logoutPromise;
      });

      expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined();
      expect(publishCrossTabEvent).toHaveBeenCalledTimes(1);
      expect(publishCrossTabEvent).toHaveBeenCalledWith({
        type: CROSS_TAB_EVENT_TYPE.AUTH_LOGOUT,
        payload: {},
      });
      expect(mockNavigate).toHaveBeenCalled();
      expect(mockNavigate.mock.calls.every(([route]) => route === ROUTES.LOGIN)).toBe(true);
      expect(mutationOptions[1]?.onSettled).toBeUndefined();
    },
  );
});

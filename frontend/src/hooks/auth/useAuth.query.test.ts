import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import React from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import type { AuthRecoveryPolicy } from "@/hooks/api/authRecovery";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess } from "@/test/utils/test-utils";
import { CROSS_TAB_EVENT_TYPE } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";
import { AuthProvider } from "./useAuth";

const mockNavigate = vi.fn();
let mockPathname = "/dashboard";
const publishCrossTabEvent = vi.hoisted(() => vi.fn());
const subscribeCrossTabEvent = vi.hoisted(() => vi.fn(() => () => undefined));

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

vi.mock("@/services/crossTabEvents", () => ({
  CROSS_TAB_EVENT_TYPE,
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: publishCrossTabEvent,
    subscribe: subscribeCrossTabEvent,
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

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: React.ReactNode }) =>
    React.createElement(
      QueryClientProvider,
      { client: queryClient },
      React.createElement(AuthProvider, null, children),
    );
};

describe("useAuth queryFn behavior", () => {
  let queryClient: QueryClient;
  let lastQueryFn: ((signal: AbortSignal) => Promise<unknown>) | null = null;
  let lastAuthRecoveryPolicy: AuthRecoveryPolicy<unknown> | null = null;
  let lastQueryEnabled: unknown;

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(authService.getCurrentUser).mockResolvedValue(user);
    mockPathname = "/dashboard";
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    lastQueryFn = null;
    lastAuthRecoveryPolicy = null;
    lastQueryEnabled = undefined;
    authRecoveryService.resetForTesting();

    vi.mocked(useApiQuery).mockImplementation((options) => {
      const opts = options;
      if (opts?.queryKey?.[0] === CACHE_KEYS.AUTH_USER?.[0]) {
        lastQueryFn = opts.queryFn ?? null;
        lastAuthRecoveryPolicy = opts.authRecoveryPolicy;
        lastQueryEnabled = opts.enabled;
      }
      return createMockQuerySuccess<UserResponse, Error>(user);
    });
    vi.mocked(useApiMutation).mockReturnValue(createMockMutationResult({ isPending: false }));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("uses the common bootstrap-once policy with an AuthProvider-owned resolver", () => {
    renderHook(() => null, { wrapper: createWrapper(queryClient) });

    expect(lastAuthRecoveryPolicy).toMatchObject({
      mode: "bootstrap-once",
      resolve: expect.any(Function),
    });
    expect(lastQueryEnabled).toBe(true);
  });

  it("throws error if getCurrentUser fails with non-401 error", async () => {
    renderHook(() => null, { wrapper: createWrapper(queryClient) });
    expect(lastQueryFn).not.toBeNull();

    vi.mocked(authService.getCurrentUser).mockRejectedValueOnce(new Error("Server error"));

    await expect(lastQueryFn!(new AbortController().signal)).rejects.toThrow("Server error");
    expect(authService.getCurrentUser).toHaveBeenCalledOnce();
  });

  it("resolves the identity lookup with the caller's signal and no CSRF dependency", async () => {
    renderHook(() => null, { wrapper: createWrapper(queryClient) });
    const signal = new AbortController().signal;

    await expect(lastQueryFn!(signal)).resolves.toEqual(user);

    expect(authService.getCurrentUser).toHaveBeenCalledExactlyOnceWith({ signal });
  });

  it("invalidates a route entry only when the cached identity is stale", () => {
    vi.useFakeTimers();
    const updatedAt = Date.now();
    const invalidateQueries = vi.spyOn(queryClient, "invalidateQueries").mockResolvedValue();
    const { rerender } = renderHook(() => null, { wrapper: createWrapper(queryClient) });
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user, { updatedAt });
    invalidateQueries.mockClear();

    mockPathname = "/settings";
    rerender();
    expect(invalidateQueries).not.toHaveBeenCalled();

    vi.setSystemTime(updatedAt + 8 * 60 * 1000);
    mockPathname = "/admin";
    rerender();
    expect(invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.AUTH_USER });
    vi.useRealTimers();
  });

  it("maps every bootstrap recovery result without retrying the original request", () => {
    renderHook(() => null, { wrapper: createWrapper(queryClient) });
    expect(lastAuthRecoveryPolicy?.mode).toBe("bootstrap-once");
    const policy = lastAuthRecoveryPolicy;
    if (policy?.mode !== "bootstrap-once") {
      throw new Error("AuthProvider did not configure bootstrap-once");
    }

    const originalError = { status: 401 };
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    expect(policy.resolve({ status: "recovered" }, originalError)).toEqual(user);
    expect(policy.resolve({ status: "cache-missing" }, originalError)).toBeNull();
    expect(() => policy.resolve({ status: "auth-required" }, originalError)).toThrow();
    expect(() =>
      policy.resolve({ status: "transient-failed", error: new Error("temporary") }, originalError),
    ).toThrow();
    expect(() => policy.resolve({ status: "stale" }, originalError)).toThrow();

    queryClient.removeQueries({ queryKey: CACHE_KEYS.AUTH_USER });
    expect(() => policy.resolve({ status: "recovered" }, originalError)).toThrow(
      "Auth recovery reported recovered without a cached user",
    );
  });

  it("does not recover auth query failures on the login route", async () => {
    mockPathname = ROUTES.LOGIN;
    renderHook(() => null, { wrapper: createWrapper(queryClient) });
    expect(lastQueryFn).not.toBeNull();
    expect(lastQueryEnabled).toBe(true);
    expect(lastAuthRecoveryPolicy).toEqual({ mode: "disabled" });

    const unauthorizedError = { status: 401 };
    vi.mocked(authService.getCurrentUser).mockRejectedValueOnce(unauthorizedError);

    await expect(lastQueryFn!(new AbortController().signal)).rejects.toBe(unauthorizedError);
    expect(authService.refreshToken).not.toHaveBeenCalled();
  });
});

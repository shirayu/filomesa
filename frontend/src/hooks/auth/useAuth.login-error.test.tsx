import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { clearStorage } from "@/services/storage";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { createMockMutationResult, createMockQuerySuccess } from "@/test/utils/test-utils";
import type { LoginResponse, UserResponse } from "@/types/api/types.gen";
import { AuthProvider, useAuth } from "./useAuth";

const mockNavigate = vi.fn();
const capturedLoginMutation: {
  onSuccess?: (data: LoginResponse) => void;
  onError?: (error: unknown) => void;
} = {};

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
  useLocation: () => ({ pathname: "/login" }),
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: vi.fn(),
}));

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: vi.fn(),
}));

vi.mock("@/services/crossTabEvents", () => ({
  CROSS_TAB_EVENT_TYPE: {
    AUTH_LOGIN: "auth-login",
    AUTH_REFRESHED: "auth-refreshed",
    AUTH_LOGOUT: "auth-logout",
  },
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: vi.fn(),
    subscribe: vi.fn(() => vi.fn()),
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

const createWrapper = (queryClient: QueryClient) => {
  return ({ children }: { children: React.ReactNode }) =>
    React.createElement(
      QueryClientProvider,
      { client: queryClient },
      React.createElement(AuthProvider, null, children),
    );
};

describe("useAuth login error boundary", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    clearStorage();
    authRecoveryService.resetForTesting();
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
    capturedLoginMutation.onSuccess = undefined;
    capturedLoginMutation.onError = undefined;

    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(null));
    vi.mocked(useApiMutation).mockImplementation((options) => {
      if (!capturedLoginMutation.onSuccess && !capturedLoginMutation.onError) {
        capturedLoginMutation.onSuccess = options.onSuccess
          ? (data) => options.onSuccess?.(data, undefined, undefined, undefined)
          : undefined;
        capturedLoginMutation.onError = options.onError
          ? (error) => options.onError?.(error, undefined, undefined, undefined)
          : undefined;
      }
      return createMockMutationResult({ isPending: false });
    });
  });

  it.each([
    [new DOMException("timeout-secret", "AbortError"), "error.client.auth.loginTimeout"],
    [new TypeError("network-secret"), "error.client.auth.loginNetwork"],
    [new Error("unknown-secret"), "error.client.auth.loginUnknown"],
    [{ detail: [{ loc: [], msg: "validation-secret", type: "value_error" }] }, "error.auth.loginResponseInvalid"],
  ])("exposes only the closed code for %p", (error, expectedCode) => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      capturedLoginMutation.onError?.(error);
    });

    expect(result.current.loginError).toEqual({ code: expectedCode });
    expect(result.current.loginError).not.toHaveProperty("detail");
  });

  it("exposes only a known backend auth code", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      capturedLoginMutation.onError?.({
        detail: "backend-secret-detail",
        error_id: "11111111-1111-4111-8111-111111111111",
        error_code: "error.auth.invalidCredentials",
        category: "auth",
        workflow_error_policy: null,
      });
    });

    expect(result.current.loginError).toEqual({ code: "error.auth.invalidCredentials" });
  });

  it("projects a successful response without a user to loginResponseInvalid", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      capturedLoginMutation.onSuccess?.(
        createInvalidPayload<LoginResponse>({
          user: null,
          session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
        }),
      );
    });

    expect(result.current.loginError).toEqual({ code: "error.auth.loginResponseInvalid" });
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined();
  });
});

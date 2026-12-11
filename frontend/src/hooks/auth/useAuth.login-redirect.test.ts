import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { clearStorage } from "@/services/storage";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess } from "@/test/utils/test-utils";
import { CROSS_TAB_EVENT_TYPE } from "@/types/api/contracts.gen";
import type { LoginResponse, UserResponse } from "@/types/api/types.gen";
import { AuthProvider, useAuth } from "./useAuth";

const mockNavigate = vi.fn();
const mockPathname = "/dashboard";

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

vi.mock("@/services/crossTabEvents", () => ({ CROSS_TAB_EVENT_TYPE }));
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { publish: vi.fn(), subscribe: vi.fn(() => () => undefined) },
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

describe("useAuth login redirectTo", () => {
  let queryClient: QueryClient;
  let mutationOptions: Array<{
    onSuccess?: (data: LoginResponse) => void;
  }> = [];

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    mutationOptions = [];
    clearStorage();
    authRecoveryService.resetForTesting();

    vi.mocked(useApiQuery).mockImplementation(() => createMockQuerySuccess<UserResponse, Error>(user));
    vi.mocked(useApiMutation).mockImplementation((options) => {
      mutationOptions.push({
        onSuccess: options.onSuccess ? (data) => options.onSuccess?.(data, undefined, undefined, undefined) : undefined,
      });
      return createMockMutationResult({ isPending: false });
    });
  });

  const triggerLoginSuccess = () => {
    act(() => {
      mutationOptions[0]?.onSuccess?.({
        user,
        session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
      });
    });
  };

  it("navigates to a safe internal redirectTo instead of ROOT on login success", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      result.current.login({ username: "alice", password: "secret" }, { redirectTo: "/protected?tab=x#section" });
    });
    triggerLoginSuccess();

    expect(mockNavigate).toHaveBeenCalledWith("/protected?tab=x#section");
  });

  it("keeps the existing ROOT fallback when redirectTo is not passed", () => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      result.current.login({ username: "alice", password: "secret" });
    });
    triggerLoginSuccess();

    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.ROOT);
    expect(queryClient.getQueryData<UserResponse>(CACHE_KEYS.AUTH_USER)?.id).toBe(user.id);
  });

  it.each([
    ["undefined redirectTo", undefined],
    ["empty redirectTo", ""],
    ["protocol-relative redirectTo", "//evil.example.com/phish"],
    ["absolute external redirectTo", "https://evil.example.com/phish"],
    ["scheme redirectTo", "javascript:alert(1)"],
    ["login route redirectTo", ROUTES.LOGIN],
  ])("falls back to ROOT when redirectTo is %s", (_label, redirectTo) => {
    const { result } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    act(() => {
      result.current.login({ username: "alice", password: "secret" }, { redirectTo });
    });
    triggerLoginSuccess();

    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.ROOT);
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import React from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { useApiMutation } from "@/hooks/api/useApiMutation";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { clearStorage } from "@/services/storage";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQueryLoading, createMockQuerySuccess } from "@/test/utils/test-utils";
import { CROSS_TAB_EVENT_TYPE } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";
import { AuthProvider, useAuth } from "./useAuth";

const mockNavigate = vi.hoisted(() => vi.fn());
let mockPathname = ROUTES.LOGIN;
const crossTabHandlers = vi.hoisted(() => new Map<string, Set<() => void>>());
const subscribeCrossTabEvent = vi.hoisted(() =>
  vi.fn((type: string, handler: () => void) => {
    const handlers = crossTabHandlers.get(type) ?? new Set<() => void>();
    handlers.add(handler);
    crossTabHandlers.set(type, handlers);
    return () => handlers.delete(handler);
  }),
);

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

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { publish: vi.fn(), subscribe: subscribeCrossTabEvent },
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

describe("useAuth login route behavior", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    mockPathname = ROUTES.LOGIN;
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    });
    crossTabHandlers.clear();
    clearStorage();
    authRecoveryService.resetForTesting();
    vi.mocked(useApiMutation).mockReturnValue(createMockMutationResult({ isPending: false }));
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(null));
  });

  it("redirects an authenticated user away from login without clearing the session", () => {
    vi.mocked(useApiQuery).mockReturnValue(createMockQuerySuccess<UserResponse | null, Error>(user));

    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    expect(authService.clearAuth).not.toHaveBeenCalled();
    expect(mockNavigate).toHaveBeenCalledOnce();
    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.ROOT, { replace: true });
  });

  it("waits for auth initialization before acting on login", () => {
    vi.mocked(useApiQuery).mockReturnValue(createMockQueryLoading<UserResponse | null, Error>());

    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });

    expect(vi.mocked(useApiQuery)).toHaveBeenCalledWith(
      expect.objectContaining({
        enabled: true,
        authRecoveryPolicy: { mode: "disabled" },
      }),
    );
    expect(authService.clearAuth).not.toHaveBeenCalled();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it.each([
    ["unauthenticated", createMockQuerySuccess<UserResponse | null, Error>(null)],
    ["expired", createMockQuerySuccess<UserResponse | null, Error>(user)],
  ] as const)("clears the local session once for confirmed %s state", (state, queryResult) => {
    vi.mocked(useApiQuery).mockReturnValue(queryResult);
    if (state === "expired") {
      authRecoveryService.requireAuth(new Error("expired"));
    }

    const { rerender } = renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
    rerender();

    expect(authService.clearAuth).toHaveBeenCalledOnce();
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it("redirects login after a successful cross-tab login", async () => {
    vi.mocked(authService.getCurrentUser).mockResolvedValue(user);
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
    mockNavigate.mockClear();
    vi.mocked(authService.clearAuth).mockClear();

    await act(async () => {
      for (const handler of crossTabHandlers.get(CROSS_TAB_EVENT_TYPE.AUTH_LOGIN) ?? []) {
        handler();
      }
      await waitFor(() => expect(authService.getCurrentUser).toHaveBeenCalledOnce());
    });

    expect(mockNavigate).toHaveBeenCalledOnce();
    expect(mockNavigate).toHaveBeenCalledWith(ROUTES.ROOT, { replace: true });
    expect(authService.clearAuth).not.toHaveBeenCalled();
  });

  it("keeps login when a cross-tab login user fetch fails", async () => {
    vi.mocked(authService.getCurrentUser).mockRejectedValue(new Error("temporary failure"));
    renderHook(() => useAuth(), { wrapper: createWrapper(queryClient) });
    mockNavigate.mockClear();
    vi.mocked(authService.clearAuth).mockClear();

    await act(async () => {
      for (const handler of crossTabHandlers.get(CROSS_TAB_EVENT_TYPE.AUTH_LOGIN) ?? []) {
        handler();
      }
      await waitFor(() => expect(authService.getCurrentUser).toHaveBeenCalledOnce());
    });

    expect(mockNavigate).not.toHaveBeenCalled();
    expect(authService.clearAuth).not.toHaveBeenCalled();
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { StrictMode } from "react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ProtectedRoute } from "@/features/auth/components/ProtectedRoute";
import { AuthRecoveryProvider } from "@/hooks/auth/authRecoveryContext";
import { createAuthRecoveryService } from "@/hooks/auth/authRecoveryService";
import { AuthProvider, useAuth } from "@/hooks/auth/useAuth";
import { apiClient } from "@/lib/api-client";
import { rememberCsrfCookieName } from "@/lib/cookies";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { CROSS_TAB_EVENT_TYPE } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";

const crossTabHandlers = vi.hoisted(() => new Map<string, Set<() => void>>());
const publishCrossTabEvent = vi.hoisted(() => vi.fn());

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    publish: publishCrossTabEvent,
    subscribe: vi.fn((type: string, handler: () => void) => {
      const handlers = crossTabHandlers.get(type) ?? new Set<() => void>();
      handlers.add(handler);
      crossTabHandlers.set(type, handlers);
      return () => handlers.delete(handler);
    }),
  },
}));

vi.mock("@/hooks/auth/authRecoveryService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/auth/authRecoveryService")>();
  return { ...actual, authRecoveryService: actual.createAuthRecoveryService() };
});

const user: UserResponse = {
  id: buildUserId("bootstrap-user"),
  username: "bootstrap-user",
  email: "bootstrap@example.com",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};

type BootstrapScenario = "valid-refresh" | "no-credentials" | "transient-refresh-failure";

interface TransportOptions {
  readonly refreshResponse?: () => Response | Promise<Response>;
}

interface TransportCounters {
  authMe: number;
  authRefresh: number;
  authLogin: number;
  authLogout: number;
}

const jsonResponse = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });

const authError = (code: string) => ({
  detail: "Authentication failed",
  error_code: code,
  category: "auth",
  timestamp: "2026-08-31T00:00:00Z",
});

const setTestCookie = (value: string) => {
  Object.defineProperty(document, "cookie", { value, configurable: true, writable: true });
};

const installTransport = (scenario: BootstrapScenario, options: TransportOptions = {}): TransportCounters => {
  const counters: TransportCounters = { authMe: 0, authRefresh: 0, authLogin: 0, authLogout: 0 };

  const handleAuthMe = () => {
    counters.authMe += 1;
    if (counters.authMe === 1) {
      return jsonResponse(authError("error.auth.tokenExpired"), 401);
    }
    return scenario === "valid-refresh" ? jsonResponse(user) : jsonResponse(authError("error.auth.tokenMissing"), 401);
  };
  const handleAuthRefresh = () => {
    counters.authRefresh += 1;
    if (options.refreshResponse) {
      return options.refreshResponse();
    }
    if (scenario === "valid-refresh") {
      return jsonResponse({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() });
    }
    return scenario === "no-credentials"
      ? jsonResponse(authError("error.auth.tokenMissing"), 401)
      : jsonResponse({ detail: "upstream unavailable" }, 503);
  };
  const handleLogin = () => {
    counters.authLogin += 1;
    return jsonResponse({ user, session_expires_at: user.session_expires_at });
  };
  const handleLogout = () => {
    counters.authLogout += 1;
    return new Response(null, { status: 204 });
  };
  const handlers = new Map<string, () => Response | Promise<Response>>([
    ["/api/users/me", handleAuthMe],
    ["/auth/refresh", handleAuthRefresh],
    ["/auth/login", handleLogin],
    ["/auth/logout", handleLogout],
    ["/auth/csrf", () => new Response(null, { status: 204 })],
  ]);

  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input);
      const pathname = new URL(request.url).pathname;
      const handler = handlers.get(pathname);
      if (!handler) {
        throw new Error(`Unexpected auth transport request: ${pathname}`);
      }
      return handler();
    }),
  );
  return counters;
};

const AuthStateProbe = () => {
  const { authStatus, isLoading, login, logout } = useAuth();
  return (
    <div>
      <output data-testid="auth-status">{authStatus}</output>
      <output data-testid="auth-loading">{String(isLoading)}</output>
      <button type="button" onClick={() => login({ username: "user", password: "password" }, { redirect: false })}>
        login
      </button>
      <button type="button" onClick={logout}>
        logout
      </button>
    </div>
  );
};

const renderAuthTree = (pathname: string, strictMode: boolean, queryClient: QueryClient) => {
  const service = createAuthRecoveryService();
  const children = (
    <QueryClientProvider client={queryClient}>
      <AuthRecoveryProvider service={service}>
        <MemoryRouter initialEntries={[pathname]}>
          <AuthProvider>
            <AuthStateProbe />
          </AuthProvider>
        </MemoryRouter>
      </AuthRecoveryProvider>
    </QueryClientProvider>
  );
  const tree = strictMode ? <StrictMode>{children}</StrictMode> : children;
  return { service, ...render(tree) };
};

const createQueryClient = () =>
  new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  });

const createDeferred = <T,>() => {
  let resolve!: (value: T | PromiseLike<T>) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });
  return { promise, resolve, reject };
};

// Independent of the backend naming rule: a `Secure` deployment stores the CSRF cookie under a prefixed name.
const CSRF_COOKIE_NAME = "__Secure-filomesa_csrf_token";

describe("AuthProvider bootstrap transport contract", () => {
  beforeEach(() => {
    crossTabHandlers.clear();
    publishCrossTabEvent.mockReset();
    rememberCsrfCookieName(CSRF_COOKIE_NAME);
    setTestCookie(`${CSRF_COOKIE_NAME}=test-csrf`);
    apiClient.setConfig({ baseUrl: "http://localhost:8000" });
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
    setTestCookie("");
  });

  it.each([
    ["/dashboard", false],
    ["/dashboard", true],
    ["/", false],
    ["/admin", false],
  ])("shares a valid-refresh bootstrap episode on %s under strictMode=%s", async (pathname, strictMode) => {
    const counters = installTransport("valid-refresh");
    const queryClient = createQueryClient();

    renderAuthTree(pathname, strictMode, queryClient);

    await waitFor(() => expect(screen.getByTestId("auth-status")).toHaveTextContent("authenticated"));
    expect(counters).toMatchObject({ authMe: 2, authRefresh: 1, authLogin: 0, authLogout: 0 });
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toEqual(user);
    expect(publishCrossTabEvent).toHaveBeenCalledWith({ type: CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED, payload: {} });
  });

  it("opens protected content from /me alone when the CSRF cookie is absent and never prepares CSRF", async () => {
    setTestCookie("");
    const startedRequests: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((input: RequestInfo | URL) => {
        const request = input instanceof Request ? input : new Request(input);
        const pathname = new URL(request.url).pathname;
        startedRequests.push(pathname);
        if (pathname === "/api/users/me") {
          return Promise.resolve(jsonResponse(user));
        }
        throw new Error(`Unexpected auth transport request: ${pathname}`);
      }),
    );

    const queryClient = createQueryClient();
    const service = createAuthRecoveryService();
    render(
      <QueryClientProvider client={queryClient}>
        <AuthRecoveryProvider service={service}>
          <MemoryRouter initialEntries={["/dashboard"]}>
            <AuthProvider>
              <ProtectedRoute>
                <div data-testid="protected-content">protected</div>
              </ProtectedRoute>
            </AuthProvider>
          </MemoryRouter>
        </AuthRecoveryProvider>
      </QueryClientProvider>,
    );

    expect(await screen.findByTestId("protected-content")).toHaveTextContent("protected");
    expect(startedRequests).toEqual(["/api/users/me"]);
  });

  it.each([false, true])("returns null for a cacheless bootstrap under strictMode=%s", async (strictMode) => {
    const counters = installTransport("no-credentials");
    const queryClient = createQueryClient();

    renderAuthTree("/dashboard", strictMode, queryClient);

    await waitFor(() => expect(screen.getByTestId("auth-loading")).toHaveTextContent("false"));
    expect(screen.getByTestId("auth-status")).toHaveTextContent("unauthenticated");
    expect(counters).toMatchObject({ authMe: 2, authRefresh: 1, authLogin: 0, authLogout: 0 });
    expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeNull();
    expect(queryClient.getQueryState(CACHE_KEYS.AUTH_USER)?.fetchFailureCount).toBe(0);
  });

  it("preserves the original auth error when refresh fails transiently", async () => {
    const counters = installTransport("transient-refresh-failure");
    const queryClient = createQueryClient();

    renderAuthTree("/dashboard", false, queryClient);

    await waitFor(() => expect(queryClient.getQueryState(CACHE_KEYS.AUTH_USER)?.status).toBe("error"));
    expect(counters).toMatchObject({ authMe: 1, authRefresh: 1 });
    expect(queryClient.getQueryState(CACHE_KEYS.AUTH_USER)?.error).toMatchObject({ status: 401 });
    expect(publishCrossTabEvent).not.toHaveBeenCalledWith({ type: CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED, payload: {} });
  });

  it("loads identity on the login route without recovery and verifies cross-tab login directly", async () => {
    const counters = installTransport("no-credentials");
    const queryClient = createQueryClient();

    renderAuthTree("/login", false, queryClient);

    await waitFor(() => expect(screen.getByTestId("auth-loading")).toHaveTextContent("false"));
    const authMeBeforeCrossTabLogin = counters.authMe;
    expect(authMeBeforeCrossTabLogin).toBeGreaterThan(0);
    expect(counters.authRefresh).toBe(0);

    await act(async () => {
      for (const handler of crossTabHandlers.get(CROSS_TAB_EVENT_TYPE.AUTH_LOGIN) ?? []) {
        handler();
      }
    });

    await waitFor(() => expect(counters.authMe).toBeGreaterThan(authMeBeforeCrossTabLogin));
    expect(counters.authRefresh).toBe(0);
  });

  it("keeps expired overlay login from starting background recovery", async () => {
    const counters = installTransport("valid-refresh");
    const queryClient = createQueryClient();
    const service = createAuthRecoveryService();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    service.requireAuth(new Error("expired"));

    const children = (
      <QueryClientProvider client={queryClient}>
        <AuthRecoveryProvider service={service}>
          <MemoryRouter initialEntries={["/dashboard"]}>
            <AuthProvider>
              <AuthStateProbe />
            </AuthProvider>
          </MemoryRouter>
        </AuthRecoveryProvider>
      </QueryClientProvider>
    );
    render(children);

    expect(await screen.findByTestId("auth-status")).toHaveTextContent("expired");
    expect(counters).toMatchObject({ authMe: 0, authRefresh: 0 });
  });

  it("does not let a stale bootstrap restore auth after logout", async () => {
    const refresh = createDeferred<Response>();
    const counters = installTransport("valid-refresh", { refreshResponse: () => refresh.promise });
    const queryClient = createQueryClient();
    const { service } = renderAuthTree("/dashboard", false, queryClient);

    await waitFor(() => expect(counters.authRefresh).toBe(1));
    await act(async () => {
      screen.getByRole("button", { name: "logout" }).click();
      refresh.resolve(jsonResponse({ session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() }));
      await refresh.promise;
    });

    await waitFor(() => expect(queryClient.getQueryData(CACHE_KEYS.AUTH_USER)).toBeUndefined());
    expect(service.getAuthRequiredSnapshot()).toBeNull();
    expect(counters).toMatchObject({ authMe: 1, authRefresh: 1 });
    expect(publishCrossTabEvent).not.toHaveBeenCalledWith({ type: CROSS_TAB_EVENT_TYPE.AUTH_REFRESHED, payload: {} });
  });
});

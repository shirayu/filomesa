import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { AuthRecoveryProvider } from "@/hooks/auth/authRecoveryContext";
import { createAuthRecoveryService } from "@/hooks/auth/authRecoveryService";
import { AuthProvider, useAuth } from "@/hooks/auth/useAuth";
import { apiClient } from "@/lib/api-client";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_CSRF_HEADER_NAME } from "@/types/api/contracts.gen";
import { logoutAuthLogoutPost } from "@/types/api/sdk.gen";
import type { UserResponse } from "@/types/api/types.gen";

// Real api-client, real recovery service and real useAuth; only the fetch boundary and cross-tab bus are fakes.
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { publish: vi.fn(), subscribe: vi.fn(() => () => undefined) },
}));

vi.mock("@/hooks/auth/authRecoveryService", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/hooks/auth/authRecoveryService")>();
  return { ...actual, authRecoveryService: actual.createAuthRecoveryService() };
});

vi.mock("@/hooks/auth/refreshLockService", () => ({
  refreshLockService: {
    runExclusive: vi.fn((callback: (context: { acquired: boolean; acquiredAfterWait: boolean }) => unknown) =>
      callback({ acquired: true, acquiredAfterWait: false }),
    ),
  },
}));

const ISSUED_CSRF_VALUE = "issued-csrf-value";
const SESSION_LIFETIME_MS = 600_000;

interface RecordedRequest {
  readonly method: string;
  readonly pathname: string;
  readonly csrfHeader: string | null;
}

interface Transport {
  readonly requests: RecordedRequest[];
  count(method: string, pathname: string): number;
}

type CsrfBehavior = "store-cookie" | "do-not-store-cookie" | "hold";

const jsonResponse = (body: unknown, status = 200): Response =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const setTestCookie = (value: string) => {
  Object.defineProperty(document, "cookie", { value, configurable: true, writable: true });
};

const buildUser = (): UserResponse => ({
  id: buildUserId("transport-user"),
  username: "transport-user",
  email: "transport@example.com",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + SESSION_LIFETIME_MS).toISOString(),
});

// Independent of the backend naming rule: the server reports the name a `Secure` deployment stores the cookie under.
const CSRF_COOKIE_NAME = "__Secure-filomesa_csrf_token";

const installTransport = (
  csrfBehavior: CsrfBehavior,
  options: { readonly csrfGate?: Promise<void>; readonly meResponse?: () => Response } = {},
): Transport => {
  const requests: RecordedRequest[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (input: RequestInfo | URL) => {
      const request = input instanceof Request ? input : new Request(input);
      const pathname = new URL(request.url).pathname;
      requests.push({
        method: request.method,
        pathname,
        csrfHeader: request.headers.get(AUTH_CSRF_HEADER_NAME),
      });
      if (pathname === "/auth/csrf") {
        if (csrfBehavior === "hold") {
          await options.csrfGate;
        }
        if (csrfBehavior !== "do-not-store-cookie") {
          setTestCookie(`${CSRF_COOKIE_NAME}=${ISSUED_CSRF_VALUE}`);
        }
        return jsonResponse({ cookie_name: CSRF_COOKIE_NAME });
      }
      if (pathname === "/auth/logout") {
        return new Response(null, { status: 204 });
      }
      if (pathname === "/api/users/me" && options.meResponse) {
        return options.meResponse();
      }
      throw new Error(`Unexpected transport request: ${request.method} ${pathname}`);
    }),
  );
  return {
    requests,
    count: (method, pathname) =>
      requests.filter((entry) => entry.method === method && entry.pathname === pathname).length,
  };
};

const AuthStatusProbe = () => {
  const { authStatus } = useAuth();
  return <output data-testid="auth-status">{authStatus}</output>;
};

const renderAuthTree = (queryClient: QueryClient) => {
  const service = createAuthRecoveryService();
  render(
    <QueryClientProvider client={queryClient}>
      <AuthRecoveryProvider service={service}>
        <MemoryRouter initialEntries={["/dashboard"]}>
          <AuthProvider>
            <AuthStatusProbe />
          </AuthProvider>
        </MemoryRouter>
      </AuthRecoveryProvider>
    </QueryClientProvider>,
  );
  return service;
};

const createQueryClient = () =>
  new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });

describe("auth transport contract through the real api-client", () => {
  beforeEach(() => {
    setTestCookie("");
    apiClient.setConfig({ baseUrl: "http://localhost:8000" });
  });

  afterEach(() => {
    cleanup();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    setTestCookie("");
  });

  it("sends no write while CSRF preparation is pending, then sends the issued token in the header", async () => {
    let releaseCsrf!: () => void;
    const csrfGate = new Promise<void>((resolve) => {
      releaseCsrf = resolve;
    });
    const transport = installTransport("hold", { csrfGate });

    const write = logoutAuthLogoutPost({ client: apiClient });
    await waitFor(() => expect(transport.count("GET", "/auth/csrf")).toBe(1));
    expect(transport.count("POST", "/auth/logout")).toBe(0);

    releaseCsrf();
    await write;

    expect(transport.requests.map((entry) => `${entry.method} ${entry.pathname}`)).toEqual([
      "GET /auth/csrf",
      "POST /auth/logout",
    ]);
    expect(transport.requests[1]?.csrfHeader).toBe(ISSUED_CSRF_VALUE);
  });

  it("authenticates from the initial /me alone without preparing CSRF when no cookie exists", async () => {
    const user = buildUser();
    const transport = installTransport("store-cookie", { meResponse: () => jsonResponse(user) });

    renderAuthTree(createQueryClient());

    await waitFor(() => expect(screen.getByTestId("auth-status")).toHaveTextContent("authenticated"));
    expect(transport.count("GET", "/api/users/me")).toBe(1);
    expect(transport.count("GET", "/auth/csrf")).toBe(0);
    expect(transport.count("POST", "/auth/refresh")).toBe(0);
  });

  it("ends auto-renewal in one auth-required notification after bounded retries when the cookie is never stored", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout", "Date"] });
    const transport = installTransport("do-not-store-cookie");
    const queryClient = createQueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, buildUser());
    const authRequired = vi.fn();
    const service = renderAuthTree(queryClient);
    service.subscribeAuthRequired(authRequired);

    const advance = (ms: number) =>
      act(async () => {
        await vi.advanceTimersByTimeAsync(ms);
      });

    // Session lives 600s; renewal fires 120s before expiry (480s), then retries after 10s, 30s and 60s.
    await advance(479_000);
    expect(transport.count("GET", "/auth/csrf")).toBe(0);
    await advance(2_000);
    expect(transport.count("GET", "/auth/csrf")).toBe(1);
    await advance(10_000);
    expect(transport.count("GET", "/auth/csrf")).toBe(2);
    await advance(30_000);
    expect(transport.count("GET", "/auth/csrf")).toBe(3);
    expect(authRequired).not.toHaveBeenCalled();
    await advance(60_000);

    expect(transport.count("GET", "/auth/csrf")).toBe(4);
    expect(authRequired).toHaveBeenCalledTimes(1);
    expect(service.getAuthRequiredSnapshot()).not.toBeNull();

    await advance(600_000);

    expect(transport.count("GET", "/auth/csrf")).toBe(4);
    expect(authRequired).toHaveBeenCalledTimes(1);
    expect(transport.count("POST", "/auth/refresh")).toBe(0);
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authService } from "@/hooks/auth/authService";
import { requireRequest } from "@/test/utils/typed-test-fixtures";
import { AUTH_CSRF_HEADER_NAME, RUNTIME_CONTRACT_VERSION_HEADER } from "@/types/api/contracts.gen";
import { apiClient, csrfPreparation } from "./api-client";
import { forgetCsrfCookieNameForTesting, rememberCsrfCookieName } from "./cookies";
import { CsrfCookieLostError, CsrfCookieNotStoredError } from "./csrfPreparation";

// Independent of the backend naming rule: a `Secure` deployment reports a prefixed name from GET /auth/csrf.
const CSRF_COOKIE_NAME = "__Secure-filomesa_csrf_token";

const csrfBodyResponse = () => Response.json({ cookie_name: CSRF_COOKIE_NAME });

const respondTo = (input: Request) =>
  Promise.resolve(
    new URL(input.url).pathname === "/auth/csrf" ? csrfBodyResponse() : new Response(null, { status: 204 }),
  );

const setCsrfCookie = (value: string) => {
  Object.defineProperty(document, "cookie", {
    value: value ? `${CSRF_COOKIE_NAME}=${value}` : "",
    configurable: true,
  });
};

const createDeferred = <T>() => {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((innerResolve) => {
    resolve = innerResolve;
  });
  return { promise, resolve };
};

describe("apiClient", () => {
  beforeEach(() => {
    apiClient.setConfig({ baseUrl: "http://localhost" });
    rememberCsrfCookieName(CSRF_COOKIE_NAME);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends cookies with generated API requests", () => {
    expect(apiClient.getConfig().credentials).toBe("include");
  });

  it.each([
    ["GET", () => apiClient.get],
    ["POST", () => apiClient.post],
  ] as const)("sends the runtime contract version as the decimal string on %s requests", async (_method, pick) => {
    setCsrfCookie("csrf-value");
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));

    await pick()({ baseUrl: "http://localhost", fetch: fetchMock, url: "/api/users/me" });

    const request = requireRequest(fetchMock.mock.calls[0]?.[0]);
    expect(request.headers.get(RUNTIME_CONTRACT_VERSION_HEADER)).toBe("1");
  });

  it("adds CSRF header to unsafe requests from the CSRF cookie", async () => {
    Object.defineProperty(document, "cookie", {
      value: `${CSRF_COOKIE_NAME}=csrf-value`,
      configurable: true,
    });
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));

    await apiClient.post({
      baseUrl: "http://localhost",
      fetch: fetchMock,
      url: "/auth/logout",
    });

    const request = requireRequest(fetchMock.mock.calls[0]?.[0]);
    expect(request.credentials).toBe("include");
    expect(request.headers.get(AUTH_CSRF_HEADER_NAME)).toBe("csrf-value");
  });

  it("waits for the CSRF cookie before sending an unsafe request and uses the issued value", async () => {
    setCsrfCookie("");
    const csrfResponse = createDeferred<Response>();
    const fetchMock = vi.fn((input: Request) => {
      if (new URL(input.url).pathname === "/auth/csrf") {
        return csrfResponse.promise;
      }
      return Promise.resolve(new Response(null, { status: 204 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    const write = apiClient.post({ url: "/auth/logout" });
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });
    expect(new URL(requireRequest(fetchMock.mock.calls[0]?.[0]).url).pathname).toBe("/auth/csrf");

    setCsrfCookie("issued-token");
    csrfResponse.resolve(csrfBodyResponse());
    await write;

    expect(fetchMock).toHaveBeenCalledTimes(2);
    const request = requireRequest(fetchMock.mock.calls[1]?.[0]);
    expect(request.headers.get(AUTH_CSRF_HEADER_NAME)).toBe("issued-token");
  });

  it("learns the CSRF cookie name from GET /auth/csrf before reading the cookie", async () => {
    forgetCsrfCookieNameForTesting();
    setCsrfCookie("");
    const fetchMock = vi.fn((input: Request) => {
      if (new URL(input.url).pathname === "/auth/csrf") {
        setCsrfCookie("issued-token");
      }
      return respondTo(input);
    });
    vi.stubGlobal("fetch", fetchMock);

    await apiClient.post({ url: "/auth/logout" });

    const request = requireRequest(fetchMock.mock.calls[1]?.[0]);
    expect(request.headers.get(AUTH_CSRF_HEADER_NAME)).toBe("issued-token");
  });

  it("fails an unsafe request with a typed error and sends nothing when the cookie is not stored", async () => {
    setCsrfCookie("");
    const fetchMock = vi.fn(respondTo);
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiClient.post({ url: "/auth/logout" })).rejects.toBeInstanceOf(CsrfCookieNotStoredError);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("waits for preparation even when the CSRF header is explicit, and sends nothing if the cookie stays missing", async () => {
    setCsrfCookie("");
    const fetchMock = vi.fn(respondTo);
    vi.stubGlobal("fetch", fetchMock);

    await expect(
      apiClient.post({ url: "/auth/logout", headers: { [AUTH_CSRF_HEADER_NAME]: "explicit-token" } }),
    ).rejects.toBeInstanceOf(CsrfCookieNotStoredError);

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(new URL(requireRequest(fetchMock.mock.calls[0]?.[0]).url).pathname).toBe("/auth/csrf");
  });

  it("does not send a write when the cookie disappears after preparation", async () => {
    setCsrfCookie("");
    const ensure = vi.spyOn(csrfPreparation, "ensure").mockResolvedValue(undefined);
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(apiClient.post({ url: "/auth/logout" })).rejects.toBeInstanceOf(CsrfCookieLostError);

    expect(fetchMock).not.toHaveBeenCalled();
    ensure.mockRestore();
  });

  it("shares one GET between concurrent writes, sending each write after the cookie is stored", async () => {
    setCsrfCookie("");
    const csrfResponse = createDeferred<Response>();
    const fetchMock = vi.fn((input: Request) =>
      new URL(input.url).pathname === "/auth/csrf"
        ? csrfResponse.promise
        : Promise.resolve(new Response(null, { status: 204 })),
    );
    vi.stubGlobal("fetch", fetchMock);

    const first = apiClient.post({ url: "/auth/logout" });
    const second = apiClient.post({ url: "/auth/logout-all" });
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });
    await Promise.resolve();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    setCsrfCookie("issued-token");
    csrfResponse.resolve(csrfBodyResponse());
    await Promise.all([first, second]);

    const writes = fetchMock.mock.calls.map(([input]) => requireRequest(input)).filter((r) => r.method === "POST");
    expect(writes.map((r) => new URL(r.url).pathname).sort()).toEqual(["/auth/logout", "/auth/logout-all"]);
    for (const write of writes) {
      expect(write.headers.get(AUTH_CSRF_HEADER_NAME)).toBe("issued-token");
    }
    expect(
      fetchMock.mock.calls.filter(([input]) => new URL(requireRequest(input).url).pathname === "/auth/csrf"),
    ).toHaveLength(1);
  });

  it("aborting one waiting write ends it before preparation finishes while the other is sent", async () => {
    setCsrfCookie("");
    const csrfResponse = createDeferred<Response>();
    const fetchMock = vi.fn((input: Request) =>
      new URL(input.url).pathname === "/auth/csrf"
        ? csrfResponse.promise
        : Promise.resolve(new Response(null, { status: 204 })),
    );
    vi.stubGlobal("fetch", fetchMock);
    const abortedWrite = new AbortController();

    const aborted = apiClient.post({ url: "/auth/logout", signal: abortedWrite.signal });
    const surviving = apiClient.post({ url: "/auth/logout-all" });
    await vi.waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });
    abortedWrite.abort();
    await expect(aborted).rejects.toBeDefined();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    setCsrfCookie("issued-token");
    csrfResponse.resolve(csrfBodyResponse());
    await surviving;

    const writes = fetchMock.mock.calls.map(([input]) => requireRequest(input)).filter((r) => r.method === "POST");
    expect(writes.map((r) => new URL(r.url).pathname)).toEqual(["/auth/logout-all"]);
    expect(writes[0]?.headers.get(AUTH_CSRF_HEADER_NAME)).toBe("issued-token");
  });

  it("ends a refresh at its own 5 second deadline while preparation is pending, without sending the POST", async () => {
    vi.useFakeTimers();
    setCsrfCookie("");
    const fetchMock = vi.fn(
      (input: Request) =>
        new Promise<Response>((_resolve, reject) => {
          input.signal.addEventListener("abort", () => {
            reject(input.signal.reason);
          });
        }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const refresh = authService.refreshToken();
    let settled = false;
    const outcome = refresh.then(
      () => {
        settled = true;
        return undefined;
      },
      (error: unknown) => {
        settled = true;
        return error;
      },
    );
    await vi.advanceTimersByTimeAsync(4_999);
    expect(settled).toBe(false);
    await vi.advanceTimersByTimeAsync(1);
    expect(settled).toBe(true);
    expect(await outcome).toMatchObject({ name: "AbortError" });
    // The shared preparation keeps its own 8 second budget; let it expire so it cannot leak into later tests.
    await vi.advanceTimersByTimeAsync(3_000);

    const paths = fetchMock.mock.calls.map(([input]) => new URL(requireRequest(input).url).pathname);
    expect(paths).toEqual(["/auth/csrf"]);
    vi.useRealTimers();
  });

  it("lets a waiter with a later deadline send after the shared GET completes while a refresh has already ended", async () => {
    vi.useFakeTimers();
    setCsrfCookie("");
    const csrfResponse = createDeferred<Response>();
    const fetchMock = vi.fn((input: Request) =>
      new URL(input.url).pathname === "/auth/csrf"
        ? csrfResponse.promise
        : Promise.resolve(new Response(null, { status: 204 })),
    );
    vi.stubGlobal("fetch", fetchMock);

    const refresh = authService.refreshToken();
    const refreshOutcome = expect(refresh).rejects.toMatchObject({ name: "AbortError" });
    const logout = apiClient.post({ url: "/auth/logout" });
    await vi.advanceTimersByTimeAsync(5_000);
    await refreshOutcome;

    setCsrfCookie("issued-token");
    csrfResponse.resolve(csrfBodyResponse());
    await logout;

    const methods = fetchMock.mock.calls.map(
      ([input]) => `${requireRequest(input).method} ${new URL(requireRequest(input).url).pathname}`,
    );
    expect(methods).toEqual(["GET /auth/csrf", "POST /auth/logout"]);
    vi.useRealTimers();
  });

  it("does not start CSRF preparation for safe requests", async () => {
    setCsrfCookie("");
    const ensure = vi.spyOn(csrfPreparation, "ensure");
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));

    await apiClient.get({ baseUrl: "http://localhost", fetch: fetchMock, url: "/api/users/me" });

    expect(ensure).not.toHaveBeenCalled();
    ensure.mockRestore();
  });

  it("does not overwrite an existing CSRF header", async () => {
    Object.defineProperty(document, "cookie", {
      value: `${CSRF_COOKIE_NAME}=cookie-token`,
      configurable: true,
    });
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));

    await apiClient.post({
      baseUrl: "http://localhost",
      fetch: fetchMock,
      headers: {
        [AUTH_CSRF_HEADER_NAME]: "explicit-token",
      },
      url: "/auth/logout",
    });

    const request = requireRequest(fetchMock.mock.calls[0]?.[0]);
    expect(request.headers.get(AUTH_CSRF_HEADER_NAME)).toBe("explicit-token");
  });

  it("does not add CSRF header to safe requests", async () => {
    Object.defineProperty(document, "cookie", {
      value: `${CSRF_COOKIE_NAME}=csrf-value`,
      configurable: true,
    });
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));

    await apiClient.get({
      baseUrl: "http://localhost",
      fetch: fetchMock,
      url: "/api/users/me",
    });

    const request = requireRequest(fetchMock.mock.calls[0]?.[0]);
    expect(request.headers.has(AUTH_CSRF_HEADER_NAME)).toBe(false);
  });

  it("adds response status to generated client errors", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: "missing token",
          error_code: "error.auth.tokenMissing",
          category: "auth",
          timestamp: "2026-06-16T00:00:00Z",
        }),
        { status: 401, headers: { "Content-Type": "application/json" } },
      ),
    );

    await expect(
      apiClient.get({
        baseUrl: "http://localhost",
        fetch: fetchMock,
        url: "/api/users/me",
      }),
    ).rejects.toMatchObject({ status: 401, error_code: "error.auth.tokenMissing" });
  });
});

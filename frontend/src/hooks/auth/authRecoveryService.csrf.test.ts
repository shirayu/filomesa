import { QueryClient } from "@tanstack/react-query";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { authService } from "@/hooks/auth/authService";
import { normalizeLoginError } from "@/hooks/auth/loginError";
import { apiClient } from "@/lib/api-client";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import type { UserResponse } from "@/types/api/types.gen";
import { CLIENT_ERROR_CODE } from "@/types/errors";

// Real authRecoveryService, authService and apiClient; only the fetch boundary is simulated.
vi.mock("@/hooks/auth/refreshLockService", () => ({
  refreshLockService: {
    runExclusive: vi.fn((callback: (context: { acquired: boolean; acquiredAfterWait: boolean }) => unknown) =>
      callback({ acquired: true, acquiredAfterWait: false }),
    ),
  },
}));

const user: UserResponse = {
  id: buildUserId("user-1"),
  username: "test-user",
  role: "user",
  is_active: true,
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};

describe("authRecoveryService with a browser that does not store the CSRF cookie", () => {
  beforeEach(() => {
    apiClient.setConfig({ baseUrl: "http://localhost" });
    Object.defineProperty(document, "cookie", { value: "", configurable: true });
    authRecoveryService.resetForTesting();
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  it("reaches auth-required after the bounded retries without sending refresh or leaking transient failures", async () => {
    const paths: string[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn((input: Request) => {
        paths.push(new URL(input.url).pathname);
        // The server reports the cookie name, but this browser never stores the cookie.
        return Promise.resolve(Response.json({ cookie_name: "__Secure-filomesa_csrf_token" }));
      }),
    );
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const authRequired = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequired);

    for (let attempt = 0; attempt < 3; attempt += 1) {
      await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "transient-failed" });
    }
    expect(authRequired).not.toHaveBeenCalled();

    await expect(authRecoveryService.recover(queryClient)).resolves.toMatchObject({ status: "auth-required" });

    expect(authRequired).toHaveBeenCalledTimes(1);
    expect(paths).toEqual(["/auth/csrf", "/auth/csrf", "/auth/csrf", "/auth/csrf"]);
  });

  it("never requires re-login when preparation keeps timing out, even beyond the retry limit", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (input: Request) =>
          new Promise<Response>((_resolve, reject) => {
            input.signal.addEventListener("abort", () => {
              reject(input.signal.reason);
            });
          }),
      ),
    );
    const queryClient = new QueryClient();
    queryClient.setQueryData(CACHE_KEYS.AUTH_USER, user);
    const authRequired = vi.fn();
    authRecoveryService.subscribeAuthRequired(authRequired);

    for (let attempt = 0; attempt < 6; attempt += 1) {
      const result = authRecoveryService.recover(queryClient);
      await vi.advanceTimersByTimeAsync(8_000);
      await expect(result).resolves.toMatchObject({ status: "transient-failed" });
    }

    expect(authRequired).not.toHaveBeenCalled();
  });

  it("classifies an expired preparation as a login timeout", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn(
        (input: Request) =>
          new Promise<Response>((_resolve, reject) => {
            input.signal.addEventListener("abort", () => {
              reject(input.signal.reason);
            });
          }),
      ),
    );

    const login = authService
      .login({ username: "u", password: "p" })
      .catch((error: unknown) => normalizeLoginError(error));
    await vi.advanceTimersByTimeAsync(8_000);

    await expect(login).resolves.toEqual({ code: CLIENT_ERROR_CODE.LOGIN_TIMEOUT });
  });
});

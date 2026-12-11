import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authService } from "./authService";

vi.mock("@/types/api/sdk.gen", () => ({
  getCsrfTokenAuthCsrfGet: vi.fn(),
  loginAuthLoginPost: vi.fn(),
  logoutAuthLogoutPost: vi.fn(),
  logoutAllAuthSessionsDelete: vi.fn(),
  getMeApiUsersMeGet: vi.fn(),
  refreshTokenAuthRefreshPost: vi.fn(),
}));

import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createApiResponse } from "@/test/utils/typed-test-fixtures";
import {
  getMeApiUsersMeGet,
  loginAuthLoginPost,
  logoutAllAuthSessionsDelete,
  logoutAuthLogoutPost,
  refreshTokenAuthRefreshPost,
} from "@/types/api/sdk.gen";
import type { LoginResponse, LogoutResponse, RefreshTokenResponse, UserResponse } from "@/types/api/types.gen";
import { trustedDurationMilliseconds } from "@/types/semantic-types.gen";

const AUTH_TIMEOUT_REFRESH_MS = 5_000;
const AUTH_TIMEOUT_GET_ME_MS = 8_000;
const AUTH_TIMEOUT_LOGIN_MS = 10_000;
const AUTH_TIMEOUT_LOGOUT_MS = 10_000;

const abortError = () => new DOMException("The operation timed out.", "AbortError");

describe("authService", () => {
  const user: UserResponse = {
    id: buildUserId("user-1"),
    username: "alice",
    email: "alice@example.com",
    role: "admin",
    is_active: true,
    session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("returns the login response from the login endpoint", async () => {
    const auth: LoginResponse = { user, session_expires_at: new Date(Date.now() + 600 * 1000).toISOString() };
    vi.mocked(loginAuthLoginPost).mockResolvedValue({ data: auth, error: undefined });

    await expect(authService.login({ username: "alice", password: "secret" })).resolves.toBe(auth);

    expect(loginAuthLoginPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      body: { username: "alice", password: "secret" },
      signal: expect.any(AbortSignal),
    });
  });

  it("calls the logout endpoint on logout, returning the generated response", async () => {
    const logoutResponse: LogoutResponse = { message: "Logged out", remaining_active_session_count: 2 };
    vi.mocked(logoutAuthLogoutPost).mockResolvedValue({ data: logoutResponse, error: undefined });

    await expect(authService.logout()).resolves.toBe(logoutResponse);

    expect(logoutAuthLogoutPost).toHaveBeenCalledWith({ client: expect.any(Object), signal: expect.any(AbortSignal) });
  });

  it("calls the logout-all endpoint on logoutAll, returning the generated response", async () => {
    const logoutAllResponse: LogoutResponse = { message: "Logged out everywhere", remaining_active_session_count: 0 };
    vi.mocked(logoutAllAuthSessionsDelete).mockResolvedValue({ data: logoutAllResponse, error: undefined });

    await expect(authService.logoutAll()).resolves.toBe(logoutAllResponse);

    expect(logoutAllAuthSessionsDelete).toHaveBeenCalledWith({
      client: expect.any(Object),
      signal: expect.any(AbortSignal),
    });
  });

  it("calls current-user endpoint", async () => {
    vi.mocked(getMeApiUsersMeGet).mockResolvedValue({ data: user, error: undefined });

    await expect(authService.getCurrentUser()).resolves.toBe(user);
    expect(getMeApiUsersMeGet).toHaveBeenCalledWith({ client: expect.any(Object), signal: expect.any(AbortSignal) });
  });

  it("returns refresh metadata without exposing an access token", async () => {
    const refreshResponse: RefreshTokenResponse = {
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    };
    vi.mocked(refreshTokenAuthRefreshPost).mockResolvedValue(createApiResponse(refreshResponse));

    await expect(authService.refreshToken()).resolves.toBe(refreshResponse);
    expect(refreshTokenAuthRefreshPost).toHaveBeenCalledWith({
      client: expect.any(Object),
      signal: expect.any(AbortSignal),
    });
  });

  it("propagates refresh errors", async () => {
    vi.mocked(refreshTokenAuthRefreshPost).mockRejectedValue(new Error("Token refresh failed"));

    await expect(authService.refreshToken()).rejects.toThrow("Token refresh failed");
  });

  it("aborts refreshToken after the refresh timeout", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    vi.mocked(refreshTokenAuthRefreshPost).mockImplementation((options) => {
      signal = options?.signal ?? undefined;
      return new Promise<never>((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => {
          reject(abortError());
        });
      });
    });

    const request = authService.refreshToken();
    const expectedRejection = expect(request).rejects.toMatchObject({ name: "AbortError" });
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(AUTH_TIMEOUT_REFRESH_MS - 1);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    await expectedRejection;
    expect(vi.getTimerCount()).toBe(0);
  });

  it("uses the default getCurrentUser timeout", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    vi.mocked(getMeApiUsersMeGet).mockImplementation((options) => {
      signal = options?.signal ?? undefined;
      return new Promise<never>((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => {
          reject(abortError());
        });
      });
    });

    const request = authService.getCurrentUser();
    const expectedRejection = expect(request).rejects.toMatchObject({ name: "AbortError" });
    await vi.advanceTimersByTimeAsync(AUTH_TIMEOUT_GET_ME_MS - 1);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    await expectedRejection;
    expect(vi.getTimerCount()).toBe(0);
  });

  it("uses an explicit getCurrentUser timeout", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    vi.mocked(getMeApiUsersMeGet).mockImplementation((options) => {
      signal = options?.signal ?? undefined;
      return new Promise<never>((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => {
          reject(abortError());
        });
      });
    });

    const request = authService.getCurrentUser({ timeoutMs: trustedDurationMilliseconds(3_000) });
    const expectedRejection = expect(request).rejects.toMatchObject({ name: "AbortError" });
    await vi.advanceTimersByTimeAsync(2_999);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    await expectedRejection;
    expect(vi.getTimerCount()).toBe(0);
  });

  it("aborts login after the login timeout", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    vi.mocked(loginAuthLoginPost).mockImplementation((options) => {
      signal = options.signal ?? undefined;
      return new Promise<never>((_resolve, reject) => {
        options.signal?.addEventListener("abort", () => {
          reject(abortError());
        });
      });
    });

    const request = authService.login({ username: "alice", password: "secret" });
    const expectedRejection = expect(request).rejects.toMatchObject({ name: "AbortError" });
    await vi.advanceTimersByTimeAsync(AUTH_TIMEOUT_LOGIN_MS - 1);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    await expectedRejection;
    expect(vi.getTimerCount()).toBe(0);
  });

  it("aborts logout after the logout timeout", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    vi.mocked(logoutAuthLogoutPost).mockImplementation((options) => {
      signal = options?.signal ?? undefined;
      return new Promise<never>((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => {
          reject(abortError());
        });
      });
    });

    const request = authService.logout();
    const expectedRejection = expect(request).rejects.toMatchObject({ name: "AbortError" });
    await vi.advanceTimersByTimeAsync(AUTH_TIMEOUT_LOGOUT_MS - 1);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    await expectedRejection;
    expect(vi.getTimerCount()).toBe(0);
  });

  it("aborts logoutAll after the logout timeout", async () => {
    vi.useFakeTimers();
    let signal: AbortSignal | undefined;
    vi.mocked(logoutAllAuthSessionsDelete).mockImplementation((options) => {
      signal = options?.signal ?? undefined;
      return new Promise<never>((_resolve, reject) => {
        options?.signal?.addEventListener("abort", () => {
          reject(abortError());
        });
      });
    });

    const request = authService.logoutAll();
    const expectedRejection = expect(request).rejects.toMatchObject({ name: "AbortError" });
    await vi.advanceTimersByTimeAsync(AUTH_TIMEOUT_LOGOUT_MS - 1);
    expect(signal?.aborted).toBe(false);

    await vi.advanceTimersByTimeAsync(1);
    await expectedRejection;
    expect(vi.getTimerCount()).toBe(0);
  });

  it("clears timeout after a successful request", async () => {
    vi.useFakeTimers();
    const refreshResponse: RefreshTokenResponse = {
      session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
    };
    vi.mocked(refreshTokenAuthRefreshPost).mockResolvedValue(createApiResponse(refreshResponse));

    await expect(authService.refreshToken()).resolves.toBe(refreshResponse);
    expect(vi.getTimerCount()).toBe(0);
  });

  it("clears timeout when an SDK function throws synchronously", async () => {
    vi.useFakeTimers();
    vi.mocked(refreshTokenAuthRefreshPost).mockImplementation(() => {
      throw new Error("SDK setup failed");
    });

    await expect(authService.refreshToken()).rejects.toThrow("SDK setup failed");
    expect(vi.getTimerCount()).toBe(0);
  });
});

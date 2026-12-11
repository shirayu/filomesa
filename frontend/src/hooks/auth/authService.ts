import { apiClient } from "@/lib/api-client";
import {
  getMeApiUsersMeGet,
  loginAuthLoginPost,
  logoutAllAuthSessionsDelete,
  logoutAuthLogoutPost,
  refreshTokenAuthRefreshPost,
} from "@/types/api/sdk.gen";
import type {
  BodyLoginAuthLoginPost,
  LoginResponse,
  LogoutResponse,
  RefreshTokenResponse,
  UserResponse,
} from "@/types/api/types.gen";
import { type DurationMilliseconds, trustedDurationMilliseconds } from "@/types/semantic-types.gen";

const AUTH_TIMEOUT_REFRESH_MS = trustedDurationMilliseconds(5_000);
const AUTH_TIMEOUT_GET_ME_MS = trustedDurationMilliseconds(8_000);
const AUTH_TIMEOUT_LOGIN_MS = trustedDurationMilliseconds(10_000);
const AUTH_TIMEOUT_LOGOUT_MS = trustedDurationMilliseconds(10_000);

interface GetCurrentUserOptions {
  readonly timeoutMs?: DurationMilliseconds;
  readonly signal?: AbortSignal;
}

interface AuthRequestOptions {
  readonly signal?: AbortSignal;
}

const withTimeout = <T>(
  operation: (signal: AbortSignal) => Promise<T>,
  timeoutMs: DurationMilliseconds,
  externalSignal?: AbortSignal,
): Promise<T> => {
  const controller = new AbortController();
  const abortFromExternalSignal = () => {
    controller.abort();
  };
  if (externalSignal?.aborted) {
    controller.abort();
  } else {
    externalSignal?.addEventListener("abort", abortFromExternalSignal, { once: true });
  }
  const id = window.setTimeout(() => {
    controller.abort();
  }, timeoutMs);

  const cleanup = () => {
    window.clearTimeout(id);
    externalSignal?.removeEventListener("abort", abortFromExternalSignal);
  };

  try {
    return operation(controller.signal).finally(() => {
      cleanup();
    });
  } catch (error) {
    cleanup();
    throw error;
  }
};

export const authService = {
  async login(credentials: BodyLoginAuthLoginPost): Promise<LoginResponse> {
    const response = await withTimeout(
      (signal) =>
        loginAuthLoginPost({
          client: apiClient,
          body: credentials,
          signal,
        }),
      AUTH_TIMEOUT_LOGIN_MS,
    );
    return response.data!;
  },

  async logout(): Promise<LogoutResponse> {
    const response = await withTimeout(
      (signal) =>
        logoutAuthLogoutPost({
          client: apiClient,
          signal,
        }),
      AUTH_TIMEOUT_LOGOUT_MS,
    );
    return response.data!;
  },

  async logoutAll(): Promise<LogoutResponse> {
    const response = await withTimeout(
      (signal) =>
        logoutAllAuthSessionsDelete({
          client: apiClient,
          signal,
        }),
      AUTH_TIMEOUT_LOGOUT_MS,
    );
    return response.data!;
  },

  async getCurrentUser(options: GetCurrentUserOptions = {}): Promise<UserResponse> {
    const response = await withTimeout(
      (signal) =>
        getMeApiUsersMeGet({
          client: apiClient,
          signal,
        }),
      options.timeoutMs ?? AUTH_TIMEOUT_GET_ME_MS,
      options.signal,
    );
    return response.data!;
  },

  async refreshToken(options: AuthRequestOptions = {}): Promise<RefreshTokenResponse> {
    const response = await withTimeout(
      (signal) =>
        refreshTokenAuthRefreshPost({
          client: apiClient,
          signal,
        }),
      AUTH_TIMEOUT_REFRESH_MS,
      options.signal,
    );
    return response.data!;
  },

  clearAuth(): void {
    // Auth secrets live in httpOnly cookies and are cleared by /auth/logout.
  },
};

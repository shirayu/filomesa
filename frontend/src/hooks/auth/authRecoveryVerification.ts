import type { QueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import { normalizeApiError } from "@/hooks/api/apiError";
import type { AuthRecoveryResult } from "@/hooks/auth/authRecoveryTypes";
import { authService } from "@/hooks/auth/authService";
import { MAX_CSRF_MISSING_RETRIES } from "@/hooks/auth/tokenRefreshScheduler";
import { AUTH_ERROR_CODE } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";
import {
  type AuthSessionGeneration,
  type DurationMilliseconds,
  trustedDurationMilliseconds,
} from "@/types/semantic-types.gen";

const CROSS_TAB_REFRESH_VERIFY_DELAY_MS = trustedDurationMilliseconds(150);
const AUTH_TIMEOUT_CROSS_TAB_ME_MS = trustedDurationMilliseconds(3_000);

interface AuthRecoveryVerificationState {
  incrementCsrfMissingFailureCount(): number;
  isCurrentAuthSessionGeneration(capturedAuthSessionGeneration: AuthSessionGeneration): boolean;
  resetCsrfMissingFailureCount(): void;
}

interface AuthRecoveryVerification {
  applyRefreshResponse(
    queryClient: QueryClient,
    sessionExpiresAt: string,
    capturedAuthSessionGeneration: AuthSessionGeneration,
  ): AuthRecoveryResult;
  resolveRefreshError(
    queryClient: QueryClient,
    error: unknown,
    hadCachedUser: boolean,
    capturedAuthSessionGeneration: AuthSessionGeneration,
    signal: AbortSignal,
  ): Promise<AuthRecoveryResult>;
  verifyCurrentUserAfterRefresh(
    queryClient: QueryClient,
    capturedAuthSessionGeneration: AuthSessionGeneration,
    signal?: AbortSignal,
  ): Promise<AuthRecoveryResult>;
}

const delay = (ms: DurationMilliseconds): Promise<void> =>
  new Promise((resolve) => {
    setTimeout(resolve, ms);
  });

/** True when `/me` reports a session that outlives the one cached before the failed refresh. */
const isSessionExtended = (previousExpiresAt: string, currentExpiresAt: string | null | undefined): boolean => {
  const previousMs = Date.parse(previousExpiresAt);
  const currentMs = currentExpiresAt ? Date.parse(currentExpiresAt) : Number.NaN;
  return Number.isNaN(previousMs) || currentMs > previousMs;
};

const isCsrfMissingFailure = (error: unknown): boolean =>
  normalizeApiError(error).code === AUTH_ERROR_CODE.CSRF_TOKEN_MISSING;

export const createAuthRecoveryVerification = (state: AuthRecoveryVerificationState): AuthRecoveryVerification => {
  const resetAfterTerminalResult = (result: AuthRecoveryResult): AuthRecoveryResult => {
    if (result.status !== "transient-failed") {
      state.resetCsrfMissingFailureCount();
    }
    return result;
  };

  const resolveMissingCacheResult = (hadCachedUser: boolean): AuthRecoveryResult => {
    state.resetCsrfMissingFailureCount();
    return hadCachedUser ? { status: "auth-required" } : { status: "cache-missing" };
  };

  const applyRefreshResponse = (
    queryClient: QueryClient,
    sessionExpiresAt: string,
    capturedAuthSessionGeneration: AuthSessionGeneration,
  ): AuthRecoveryResult => {
    if (!state.isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
      return resetAfterTerminalResult({ status: "stale" });
    }

    state.resetCsrfMissingFailureCount();
    const cachedUser = queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER);
    if (!cachedUser) {
      return { status: "cache-missing" };
    }
    queryClient.setQueryData<UserResponse>(CACHE_KEYS.AUTH_USER, {
      ...cachedUser,
      session_expires_at: sessionExpiresAt,
    });
    return { status: "recovered" };
  };

  const verifyCurrentUserAfterRefresh = async (
    queryClient: QueryClient,
    capturedAuthSessionGeneration: AuthSessionGeneration,
    signal?: AbortSignal,
    previousExpiresAt?: string,
  ): Promise<AuthRecoveryResult> => {
    if (!state.isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
      return resetAfterTerminalResult({ status: "stale" });
    }

    try {
      const user = await authService.getCurrentUser({ timeoutMs: AUTH_TIMEOUT_CROSS_TAB_ME_MS, signal });
      if (!state.isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
        return resetAfterTerminalResult({ status: "stale" });
      }
      // A valid /me alone only proves the old session is alive. Another tab refreshing is visible as a later expiry.
      if (previousExpiresAt !== undefined && !isSessionExtended(previousExpiresAt, user.session_expires_at)) {
        return resetAfterTerminalResult({ status: "auth-required" });
      }
      queryClient.setQueryData<UserResponse>(CACHE_KEYS.AUTH_USER, user);
      return resetAfterTerminalResult({ status: "recovered" });
    } catch (error) {
      if (normalizeApiError(error).kind === "definite-auth") {
        return resetAfterTerminalResult({ status: "cache-missing" });
      }
      state.resetCsrfMissingFailureCount();
      return { status: "transient-failed", error };
    }
  };

  const verifyCurrentUserAfterRefreshFailure = async (
    queryClient: QueryClient,
    hadCachedUser: boolean,
    capturedAuthSessionGeneration: AuthSessionGeneration,
    signal?: AbortSignal,
  ): Promise<AuthRecoveryResult> => {
    const previousExpiresAt =
      queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER)?.session_expires_at ?? undefined;
    await delay(CROSS_TAB_REFRESH_VERIFY_DELAY_MS);
    if (!state.isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
      return resetAfterTerminalResult({ status: "stale" });
    }
    const result = await verifyCurrentUserAfterRefresh(
      queryClient,
      capturedAuthSessionGeneration,
      signal,
      previousExpiresAt,
    );
    if (result.status !== "cache-missing") {
      return resetAfterTerminalResult(result);
    }
    return resolveMissingCacheResult(hadCachedUser);
  };

  const resolveRefreshError = async (
    queryClient: QueryClient,
    error: unknown,
    hadCachedUser: boolean,
    capturedAuthSessionGeneration: AuthSessionGeneration,
    signal: AbortSignal,
  ): Promise<AuthRecoveryResult> => {
    if (!state.isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
      state.resetCsrfMissingFailureCount();
      return { status: "stale" };
    }

    const normalized = normalizeApiError(error);
    if (normalized.kind === "definite-auth") {
      state.resetCsrfMissingFailureCount();
      return await verifyCurrentUserAfterRefreshFailure(
        queryClient,
        hadCachedUser,
        capturedAuthSessionGeneration,
        signal,
      );
    }
    if (isCsrfMissingFailure(error)) {
      if (state.incrementCsrfMissingFailureCount() > MAX_CSRF_MISSING_RETRIES) {
        state.resetCsrfMissingFailureCount();
        return hadCachedUser ? { status: "auth-required" } : { status: "cache-missing" };
      }
      return { status: "transient-failed", error };
    }
    state.resetCsrfMissingFailureCount();
    return { status: "transient-failed", error };
  };

  return { applyRefreshResponse, resolveRefreshError, verifyCurrentUserAfterRefresh };
};

import type { QueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import { normalizeApiError } from "@/hooks/api/apiError";
import type { AuthRecoveryResult } from "@/hooks/auth/authRecoveryTypes";
import { createAuthRecoveryVerification } from "@/hooks/auth/authRecoveryVerification";
import { getRefreshLockFallbackBackoffMs, waitForRefreshLockFallbackBackoff } from "@/hooks/auth/authRefreshBackoff";
import { authService } from "@/hooks/auth/authService";
import { refreshLockService } from "@/hooks/auth/refreshLockService";
import type { UserResponse } from "@/types/api/types.gen";
import { type AuthSessionGeneration, trustedAuthSessionGeneration } from "@/types/semantic-types.gen";

type AuthRequiredListener = (error: unknown) => void;
type AuthRecoveredListener = () => void;
type AuthRequiredMarkerListener = () => void;
type AuthSessionGenerationListener = () => void;

export interface AuthRecoveryService {
  advanceGeneration(): void;
  canRecover(): boolean;
  setRecoveryEnabled(enabled: boolean): void;
  requireAuth(error: unknown): void;
  clearAuthRequired(): void;
  subscribeAuthRequired(listener: AuthRequiredListener): () => void;
  subscribeAuthRecovered(listener: AuthRecoveredListener): () => void;
  subscribeAuthRequiredMarker(listener: AuthRequiredMarkerListener): () => void;
  subscribeAuthSessionGeneration(listener: AuthSessionGenerationListener): () => void;
  getAuthRequiredSnapshot(): { error: unknown } | null;
  getAuthSessionGenerationSnapshot(): AuthSessionGeneration;
  verifyCurrentUser(queryClient: QueryClient): Promise<AuthRecoveryResult>;
  refresh(queryClient: QueryClient): Promise<AuthRecoveryResult>;
  recover(queryClient: QueryClient): Promise<AuthRecoveryResult>;
  resetForTesting(): void;
}

export const createAuthRecoveryService = (): AuthRecoveryService => {
  let authSessionGeneration = trustedAuthSessionGeneration(0);
  let csrfMissingFailureCount = 0;
  let recoveryEnabled = true;
  let refreshInFlight: {
    authSessionGeneration: AuthSessionGeneration;
    controller: AbortController;
    promise: Promise<AuthRecoveryResult>;
  } | null = null;
  let recoveryInFlight: {
    authSessionGeneration: AuthSessionGeneration;
    promise: Promise<AuthRecoveryResult>;
  } | null = null;
  let authRequiredSnapshot: { error: unknown } | null = null;
  const authRequiredListeners = new Set<AuthRequiredListener>();
  const authRecoveredListeners = new Set<AuthRecoveredListener>();
  const authRequiredMarkerListeners = new Set<AuthRequiredMarkerListener>();
  const authSessionGenerationListeners = new Set<AuthSessionGenerationListener>();

  const setAuthRequiredSnapshot = (snapshot: { error: unknown } | null): void => {
    if (authRequiredSnapshot === snapshot) {
      return;
    }
    authRequiredSnapshot = snapshot;
    authRequiredMarkerListeners.forEach((listener) => {
      listener();
    });
  };

  const clearAuthRequired = (): void => {
    setAuthRequiredSnapshot(null);
  };

  const isCurrentAuthSessionGeneration = (capturedAuthSessionGeneration: AuthSessionGeneration): boolean =>
    capturedAuthSessionGeneration === authSessionGeneration;

  const resetCsrfMissingFailureCount = (): void => {
    csrfMissingFailureCount = 0;
  };

  const { applyRefreshResponse, resolveRefreshError, verifyCurrentUserAfterRefresh } = createAuthRecoveryVerification({
    incrementCsrfMissingFailureCount: () => {
      csrfMissingFailureCount += 1;
      return csrfMissingFailureCount;
    },
    isCurrentAuthSessionGeneration,
    resetCsrfMissingFailureCount,
  });

  const handleRefreshLockWait = async (
    queryClient: QueryClient,
    capturedAuthSessionGeneration: AuthSessionGeneration,
    controller: AbortController,
  ): Promise<AuthRecoveryResult | null> => {
    const postWaitResult = await verifyCurrentUserAfterRefresh(
      queryClient,
      capturedAuthSessionGeneration,
      controller.signal,
    );
    if (postWaitResult.status === "recovered" || postWaitResult.status === "stale") {
      return postWaitResult;
    }
    const backoffCompleted = await waitForRefreshLockFallbackBackoff(
      getRefreshLockFallbackBackoffMs(),
      controller.signal,
    );
    if (!backoffCompleted || !isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
      return { status: "stale" };
    }
    return null;
  };

  const advanceGeneration = (): void => {
    authSessionGeneration = trustedAuthSessionGeneration(authSessionGeneration + 1);
    authSessionGenerationListeners.forEach((listener) => {
      listener();
    });
    resetCsrfMissingFailureCount();
    clearAuthRequired();
    refreshInFlight?.controller.abort();
    refreshInFlight = null;
    recoveryInFlight = null;
  };

  const requireAuth = (error: unknown): void => {
    advanceGeneration();
    recoveryEnabled = false;
    setAuthRequiredSnapshot({ error });
    authRequiredListeners.forEach((listener) => {
      listener(error);
    });
  };

  const executeRefreshExclusive = async (
    queryClient: QueryClient,
    capturedAuthSessionGeneration: AuthSessionGeneration,
    controller: AbortController,
    acquiredAfterWait: boolean,
  ): Promise<AuthRecoveryResult> => {
    const hadCachedUser = Boolean(queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER));
    try {
      if (acquiredAfterWait) {
        const lockWaitResult = await handleRefreshLockWait(queryClient, capturedAuthSessionGeneration, controller);
        if (lockWaitResult !== null) {
          return lockWaitResult;
        }
      }
      if (!isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
        resetCsrfMissingFailureCount();
        return { status: "stale" };
      }
      const refreshResponse = await authService.refreshToken({ signal: controller.signal });
      const refreshResult = applyRefreshResponse(
        queryClient,
        refreshResponse.session_expires_at,
        capturedAuthSessionGeneration,
      );
      if (refreshResult.status !== "cache-missing") {
        return refreshResult;
      }
      return await verifyCurrentUserAfterRefresh(queryClient, capturedAuthSessionGeneration, controller.signal);
    } catch (error) {
      return await resolveRefreshError(
        queryClient,
        error,
        hadCachedUser,
        capturedAuthSessionGeneration,
        controller.signal,
      );
    } finally {
      if (refreshInFlight?.authSessionGeneration === capturedAuthSessionGeneration) {
        refreshInFlight = null;
      }
    }
  };

  const refresh = async (queryClient: QueryClient): Promise<AuthRecoveryResult> => {
    const capturedAuthSessionGeneration = authSessionGeneration;
    if (refreshInFlight?.authSessionGeneration === capturedAuthSessionGeneration) {
      return refreshInFlight.promise;
    }

    const controller = new AbortController();
    const refreshPromise = refreshLockService.runExclusive(({ acquiredAfterWait }) =>
      executeRefreshExclusive(queryClient, capturedAuthSessionGeneration, controller, acquiredAfterWait),
    );

    refreshInFlight = { authSessionGeneration: capturedAuthSessionGeneration, controller, promise: refreshPromise };
    return refreshPromise;
  };

  const recover = async (queryClient: QueryClient): Promise<AuthRecoveryResult> => {
    const capturedAuthSessionGeneration = authSessionGeneration;
    if (recoveryInFlight?.authSessionGeneration === capturedAuthSessionGeneration) {
      return recoveryInFlight.promise;
    }

    const recoveryPromise = (async (): Promise<AuthRecoveryResult> => {
      try {
        const result = await refresh(queryClient);
        if (result.status === "recovered" && isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
          recoveryEnabled = true;
          clearAuthRequired();
          authRecoveredListeners.forEach((listener) => {
            listener();
          });
          return result;
        }
        if (result.status === "auth-required" && isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
          requireAuth(new Error("Authentication required"));
        }
        return result;
      } finally {
        if (recoveryInFlight?.authSessionGeneration === capturedAuthSessionGeneration) {
          recoveryInFlight = null;
        }
      }
    })();

    recoveryInFlight = { authSessionGeneration: capturedAuthSessionGeneration, promise: recoveryPromise };
    return recoveryPromise;
  };

  return {
    advanceGeneration,
    canRecover(): boolean {
      return recoveryEnabled;
    },
    setRecoveryEnabled(enabled: boolean): void {
      recoveryEnabled = enabled;
    },
    requireAuth,
    clearAuthRequired,
    subscribeAuthRequired(listener: AuthRequiredListener): () => void {
      authRequiredListeners.add(listener);
      return () => {
        authRequiredListeners.delete(listener);
      };
    },
    subscribeAuthRecovered(listener: AuthRecoveredListener): () => void {
      authRecoveredListeners.add(listener);
      return () => {
        authRecoveredListeners.delete(listener);
      };
    },
    subscribeAuthRequiredMarker(listener: AuthRequiredMarkerListener): () => void {
      authRequiredMarkerListeners.add(listener);
      return () => {
        authRequiredMarkerListeners.delete(listener);
      };
    },
    subscribeAuthSessionGeneration(listener: AuthSessionGenerationListener): () => void {
      authSessionGenerationListeners.add(listener);
      return () => {
        authSessionGenerationListeners.delete(listener);
      };
    },
    getAuthRequiredSnapshot(): { error: unknown } | null {
      return authRequiredSnapshot;
    },
    getAuthSessionGenerationSnapshot(): AuthSessionGeneration {
      return authSessionGeneration;
    },
    async verifyCurrentUser(queryClient: QueryClient): Promise<AuthRecoveryResult> {
      const capturedAuthSessionGeneration = authSessionGeneration;
      try {
        return await verifyCurrentUserAfterRefresh(queryClient, capturedAuthSessionGeneration);
      } catch (error) {
        if (!isCurrentAuthSessionGeneration(capturedAuthSessionGeneration)) {
          resetCsrfMissingFailureCount();
          return { status: "stale" };
        }
        if (normalizeApiError(error).kind === "definite-auth") {
          resetCsrfMissingFailureCount();
          return { status: "cache-missing" };
        }
        resetCsrfMissingFailureCount();
        return { status: "transient-failed", error };
      }
    },
    refresh,
    recover,
    resetForTesting(): void {
      authSessionGeneration = trustedAuthSessionGeneration(0);
      csrfMissingFailureCount = 0;
      recoveryEnabled = true;
      refreshInFlight = null;
      recoveryInFlight = null;
      authRequiredSnapshot = null;
      authRequiredListeners.clear();
      authRecoveredListeners.clear();
      authRequiredMarkerListeners.clear();
      authSessionGenerationListeners.clear();
    },
  };
};

export const authRecoveryService = createAuthRecoveryService();

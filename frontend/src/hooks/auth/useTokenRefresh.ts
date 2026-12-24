import type { QueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import {
  IDLE_CALLBACK_FALLBACK_MS,
  MIN_REFRESH_DELAY_SECONDS,
  REFRESH_BEFORE_EXPIRY_SECONDS,
  REFRESH_IMMEDIATE_THRESHOLD,
} from "@/constants/auth";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { MS_PER_SECOND } from "@/constants/time";
import { useAuthRecoveryService } from "@/hooks/auth/authRecoveryContext";
import type { AuthRecoveryResult } from "@/hooks/auth/authRecoveryTypes";
import { getRefreshRetryDelay, getSecondsUntil } from "@/hooks/auth/tokenRefreshScheduler";
import { useTokenRefreshRetryEvents } from "@/hooks/auth/useTokenRefreshRetryEvents";
import { useLatestRef } from "@/hooks/useLatestRef";
import { AUTH_STATUS, type AuthStatus } from "@/types/api/contracts.gen";
import type { UserResponse } from "@/types/api/types.gen";
import { parseDurationMilliseconds } from "@/types/semantic-types.gen";

interface UseTokenRefreshOptions {
  readonly authStatus: AuthStatus;
  readonly locationPathname: string;
  readonly queryClient: QueryClient;
}

export const useTokenRefresh = ({ authStatus, locationPathname, queryClient }: UseTokenRefreshOptions) => {
  const scheduledRefreshTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const authRecoveryService = useAuthRecoveryService();
  const refreshRetryTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const idleCallbackIdRef = useRef<number | null>(null);
  const idleFallbackTimeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const refreshRetryCountRef = useRef(0);
  const attemptRefreshRef = useRef<() => Promise<void>>(async () => undefined);
  const canRefresh = authStatus === AUTH_STATUS.AUTHENTICATED && locationPathname !== ROUTES.LOGIN;
  const canRefreshRef = useLatestRef(canRefresh);

  const clearScheduledRefreshTimeout = useCallback(() => {
    if (scheduledRefreshTimeoutRef.current) {
      clearTimeout(scheduledRefreshTimeoutRef.current);
      scheduledRefreshTimeoutRef.current = null;
    }
  }, []);

  const clearRefreshRetryTimeout = useCallback(() => {
    if (refreshRetryTimeoutRef.current) {
      clearTimeout(refreshRetryTimeoutRef.current);
      refreshRetryTimeoutRef.current = null;
    }
  }, []);

  const clearIdleRefreshTimeout = useCallback(() => {
    if (idleCallbackIdRef.current !== null && typeof window.cancelIdleCallback === "function") {
      window.cancelIdleCallback(idleCallbackIdRef.current);
    }
    idleCallbackIdRef.current = null;

    if (idleFallbackTimeoutRef.current) {
      clearTimeout(idleFallbackTimeoutRef.current);
      idleFallbackTimeoutRef.current = null;
    }
  }, []);

  const clearAllRefreshTimeouts = useCallback(() => {
    clearScheduledRefreshTimeout();
    clearRefreshRetryTimeout();
    clearIdleRefreshTimeout();
  }, [clearIdleRefreshTimeout, clearRefreshRetryTimeout, clearScheduledRefreshTimeout]);

  const resetRefreshRetryCount = useCallback(() => {
    refreshRetryCountRef.current = 0;
  }, []);

  const stopAfterTerminalAuthFailure = useCallback(() => {
    clearAllRefreshTimeouts();
    resetRefreshRetryCount();
  }, [clearAllRefreshTimeouts, resetRefreshRetryCount]);

  const scheduleRefreshRetry = useCallback(() => {
    clearRefreshRetryTimeout();
    if (!canRefreshRef.current) {
      return;
    }

    // lint: timer-lifecycle-exempt - legacy site, migrate to useTimeoutScheduler in the timer-lifecycle follow-up
    refreshRetryTimeoutRef.current = setTimeout(() => {
      refreshRetryTimeoutRef.current = null;
      if (canRefreshRef.current) {
        void attemptRefreshRef.current();
      }
    }, getRefreshRetryDelay(refreshRetryCountRef.current));
  }, [clearRefreshRetryTimeout, canRefreshRef]);

  const scheduleTokenRefresh = useCallback(() => {
    clearScheduledRefreshTimeout();
    if (!canRefreshRef.current) {
      return;
    }

    const currentUser = queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER);
    const secondsUntilExpiry = getSecondsUntil(currentUser?.session_expires_at);
    if (!currentUser || secondsUntilExpiry === null) {
      return;
    }

    const refreshDelayMs =
      secondsUntilExpiry <= REFRESH_IMMEDIATE_THRESHOLD
        ? 0
        : Math.max(
            (secondsUntilExpiry - REFRESH_BEFORE_EXPIRY_SECONDS) * MS_PER_SECOND,
            MIN_REFRESH_DELAY_SECONDS * MS_PER_SECOND,
          );
    const refreshDelay = parseDurationMilliseconds(refreshDelayMs);

    // lint: timer-lifecycle-exempt - legacy site, migrate to useTimeoutScheduler in the timer-lifecycle follow-up
    scheduledRefreshTimeoutRef.current = setTimeout(() => {
      scheduledRefreshTimeoutRef.current = null;
      void attemptRefreshRef.current();
    }, refreshDelay);
  }, [clearScheduledRefreshTimeout, queryClient, canRefreshRef]);

  const applyRefreshFailure = useCallback(() => {
    if (!canRefreshRef.current) {
      stopAfterTerminalAuthFailure();
      return;
    }

    refreshRetryCountRef.current += 1;
    scheduleRefreshRetry();
  }, [scheduleRefreshRetry, stopAfterTerminalAuthFailure, canRefreshRef]);

  const applyRecoveryResult = useCallback(
    (refreshResult: AuthRecoveryResult): boolean => {
      if (refreshResult.status === "recovered") {
        return false;
      }
      if (refreshResult.status === "auth-required") {
        stopAfterTerminalAuthFailure();
        return true;
      }
      if (refreshResult.status === "cache-missing") {
        stopAfterTerminalAuthFailure();
        return true;
      }
      if (refreshResult.status === "stale") {
        return true;
      }

      if (!canRefreshRef.current) {
        stopAfterTerminalAuthFailure();
        return true;
      }
      applyRefreshFailure();
      return true;
    },
    [applyRefreshFailure, stopAfterTerminalAuthFailure, canRefreshRef],
  );

  const prepareRefreshAttempt = useCallback((): boolean => {
    const currentUser = queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER);
    if (!canRefreshRef.current || !currentUser) {
      stopAfterTerminalAuthFailure();
      return false;
    }

    const secondsUntilExpiry = getSecondsUntil(currentUser.session_expires_at);
    if (secondsUntilExpiry !== null && secondsUntilExpiry > REFRESH_BEFORE_EXPIRY_SECONDS) {
      scheduleTokenRefresh();
      return false;
    }

    return true;
  }, [queryClient, scheduleTokenRefresh, stopAfterTerminalAuthFailure, canRefreshRef]);

  const attemptRefresh = useCallback(async () => {
    if (!canRefreshRef.current) {
      stopAfterTerminalAuthFailure();
      return;
    }

    clearRefreshRetryTimeout();

    if (!prepareRefreshAttempt()) {
      return;
    }

    return (async () => {
      try {
        const refreshResult = await authRecoveryService.recover(queryClient);
        if (applyRecoveryResult(refreshResult)) {
          return;
        }

        if (!canRefreshRef.current) {
          stopAfterTerminalAuthFailure();
          return;
        }
        resetRefreshRetryCount();
        scheduleTokenRefresh();
      } catch {
        applyRefreshFailure();
      }
    })();
  }, [
    applyRecoveryResult,
    applyRefreshFailure,
    clearRefreshRetryTimeout,
    prepareRefreshAttempt,
    queryClient,
    resetRefreshRetryCount,
    scheduleTokenRefresh,
    stopAfterTerminalAuthFailure,
    authRecoveryService,
    canRefreshRef,
  ]);

  useEffect(() => {
    attemptRefreshRef.current = attemptRefresh;
  }, [attemptRefresh]);

  useEffect(() => {
    if (canRefresh) {
      if (typeof window.requestIdleCallback === "function") {
        // lint: singleton-effect-exempt - staged AuthProvider migration owns refresh scheduling
        idleCallbackIdRef.current = window.requestIdleCallback(() => {
          idleCallbackIdRef.current = null;
          if (canRefreshRef.current) {
            scheduleTokenRefresh();
          }
        });
      } else {
        idleFallbackTimeoutRef.current = setTimeout(() => {
          idleFallbackTimeoutRef.current = null;
          if (canRefreshRef.current) {
            scheduleTokenRefresh();
          }
        }, IDLE_CALLBACK_FALLBACK_MS);
      }
    } else {
      stopAfterTerminalAuthFailure();
    }

    return () => {
      clearIdleRefreshTimeout();
      clearScheduledRefreshTimeout();
    };
  }, [
    canRefresh,
    clearIdleRefreshTimeout,
    clearScheduledRefreshTimeout,
    scheduleTokenRefresh,
    stopAfterTerminalAuthFailure,
    canRefreshRef,
  ]);

  useEffect(() => {
    return () => {
      clearAllRefreshTimeouts();
    };
  }, [clearAllRefreshTimeouts]);

  useTokenRefreshRetryEvents({
    attemptRefresh,
    canRefreshRef,
    clearRefreshRetryTimeout,
    queryClient,
    refreshRetryTimeoutRef,
    scheduleTokenRefresh,
  });

  return { clearAllRefreshTimeouts, resetRefreshRetryCount, scheduleTokenRefresh };
};

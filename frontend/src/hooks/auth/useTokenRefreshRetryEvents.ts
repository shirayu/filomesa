import type { QueryClient } from "@tanstack/react-query";
import { type RefObject, useEffect } from "react";
import { REFRESH_BEFORE_EXPIRY_SECONDS } from "@/constants/auth";
import { CACHE_KEYS } from "@/constants/cache";
import { getSecondsUntil } from "@/hooks/auth/tokenRefreshScheduler";
import type { UserResponse } from "@/types/api/types.gen";

interface UseTokenRefreshRetryEventsOptions {
  readonly attemptRefresh: () => Promise<void>;
  readonly canRefreshRef: RefObject<boolean>;
  readonly clearRefreshRetryTimeout: () => void;
  readonly queryClient: QueryClient;
  readonly refreshRetryTimeoutRef: RefObject<ReturnType<typeof setTimeout> | null>;
  readonly scheduleTokenRefresh: () => void;
}

export const useTokenRefreshRetryEvents = ({
  attemptRefresh,
  canRefreshRef,
  clearRefreshRetryTimeout,
  queryClient,
  refreshRetryTimeoutRef,
  scheduleTokenRefresh,
}: UseTokenRefreshRetryEventsOptions) => {
  useEffect(() => {
    const handleVisibilityChange = () => {
      if (document.visibilityState !== "visible" || !canRefreshRef.current) {
        return;
      }

      if (refreshRetryTimeoutRef.current) {
        clearRefreshRetryTimeout();
        void attemptRefresh();
        return;
      }

      const currentUser = queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER);
      const secondsUntilExpiry = getSecondsUntil(currentUser?.session_expires_at);
      if (secondsUntilExpiry !== null && secondsUntilExpiry <= REFRESH_BEFORE_EXPIRY_SECONDS) {
        scheduleTokenRefresh();
      }
    };

    // lint: singleton-effect-exempt - staged AuthProvider migration owns visibility refresh retry
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, [
    attemptRefresh,
    canRefreshRef,
    clearRefreshRetryTimeout,
    queryClient,
    refreshRetryTimeoutRef,
    scheduleTokenRefresh,
  ]);

  useEffect(() => {
    const handleOnline = () => {
      if (!canRefreshRef.current || !refreshRetryTimeoutRef.current) {
        return;
      }

      clearRefreshRetryTimeout();
      void attemptRefresh();
    };

    // lint: singleton-effect-exempt - staged AuthProvider migration owns online refresh retry
    window.addEventListener("online", handleOnline);
    return () => {
      window.removeEventListener("online", handleOnline);
    };
  }, [attemptRefresh, canRefreshRef, clearRefreshRetryTimeout, refreshRetryTimeoutRef]);
};

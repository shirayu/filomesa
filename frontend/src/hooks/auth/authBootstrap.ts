import type { QueryClient } from "@tanstack/react-query";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import type { AuthRecoveryResult } from "@/hooks/auth/authRecoveryTypes";
import type { UserResponse } from "@/types/api/types.gen";

export const shouldRevalidateAuthOnRouteEntry = (queryClient: QueryClient): boolean => {
  const authQuery = queryClient.getQueryState<UserResponse | null>(CACHE_KEYS.AUTH_USER);
  return (
    authQuery?.data !== undefined &&
    (authQuery.isInvalidated || Date.now() - authQuery.dataUpdatedAt >= CACHE_CONFIG.AUTH.staleTime)
  );
};

export const resolveAuthBootstrapResult = (
  queryClient: QueryClient,
  recovery: AuthRecoveryResult,
  originalError: unknown,
): UserResponse | null => {
  switch (recovery.status) {
    case "recovered": {
      const recoveredUser = queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER);
      if (!recoveredUser) {
        throw new Error("Auth recovery reported recovered without a cached user");
      }
      return recoveredUser;
    }
    case "cache-missing":
      return null;
    case "auth-required":
    case "transient-failed":
    case "stale":
      throw originalError;
    default: {
      const exhaustiveRecovery: never = recovery;
      return exhaustiveRecovery;
    }
  }
};

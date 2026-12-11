import { QueryClient } from "@tanstack/react-query";
import { DEFAULT_QUERY_CACHE_CONFIG } from "@/constants/cache";

const RETRY_DELAY_BASE_MS = 1000;
const RETRY_DELAY_MAX_MS = 30000;

/**
 * Shared exponential backoff for react-query retries:
 * 1s, 2s, 4s, ... capped at 30s.
 */
export const exponentialBackoffRetryDelay = (attemptIndex: number): number =>
  Math.min(RETRY_DELAY_BASE_MS * 2 ** attemptIndex, RETRY_DELAY_MAX_MS);

const getHttpStatus = (error: unknown): number | null => {
  if (error === null || typeof error !== "object" || !("status" in error) || typeof error.status !== "number") {
    return null;
  }
  return error.status;
};

export const createQueryClient = () => {
  return new QueryClient({
    defaultOptions: {
      queries: {
        ...DEFAULT_QUERY_CACHE_CONFIG,

        // Retry settings
        retry: (failureCount, error) => {
          // Retry strategy for HTTP status errors
          const status = getHttpStatus(error);
          if (status !== null) {
            // Don't retry 4xx errors
            if (status >= 400 && status < 500) {
              return false;
            }
          }

          // Retry other errors max 3 times
          return failureCount < 3;
        },
        retryDelay: exponentialBackoffRetryDelay,

        // Network state-based refetch control
        refetchOnWindowFocus: false,
        refetchOnReconnect: "always",
      },
      mutations: {
        // Mutation retry settings
        retry: (failureCount, error) => {
          // Retry strategy for HTTP status errors
          const status = getHttpStatus(error);
          if (status !== null) {
            // Don't retry 4xx errors
            if (status >= 400 && status < 500) {
              return false;
            }
          }

          // Retry 5xx errors and network errors max 3 times
          return failureCount < 3;
        },
        retryDelay: exponentialBackoffRetryDelay,
      },
    },
  });
};

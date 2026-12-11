import { type UseQueryOptions, type UseQueryResult, useQuery } from "@tanstack/react-query";
import type { AuthRecoveryPolicy } from "@/hooks/api/authRecovery";
import type { HttpValidationError } from "@/types/api/types.gen";
import { type ApiQueryFailurePolicy, buildQueryFailureMeta, useApiQueryRuntime } from "./useApiQueryRuntime";

export type { ApiQueryFailurePolicy } from "./useApiQueryRuntime";

interface ApiQueryOptions<TData, TError = HttpValidationError> extends Omit<UseQueryOptions<TData, TError>, "queryFn"> {
  queryFn: (signal: AbortSignal) => Promise<TData>;
  failurePolicy: ApiQueryFailurePolicy;
  authRecoveryPolicy: AuthRecoveryPolicy<TData>;
}

export const useApiQuery = <TData, TError = HttpValidationError>(
  options: ApiQueryOptions<TData, TError>,
): UseQueryResult<TData, TError> => {
  const runtime = useApiQueryRuntime();
  const { queryFn, failurePolicy, authRecoveryPolicy, meta, retry, ...queryOptions } = options;

  return useQuery({
    ...queryOptions,
    meta: buildQueryFailureMeta(meta, failurePolicy, runtime.notificationScope),
    queryFn: ({ signal, queryKey }) => runtime.execute(queryFn, signal, queryKey, authRecoveryPolicy),
    retry: retry ?? runtime.defaultRetry,
    retryDelay: runtime.retryDelay,
  });
};

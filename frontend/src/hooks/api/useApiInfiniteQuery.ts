import {
  type InfiniteData,
  type QueryFunctionContext,
  type QueryKey,
  type UseInfiniteQueryOptions,
  type UseInfiniteQueryResult,
  useInfiniteQuery,
} from "@tanstack/react-query";
import type { AuthRecoveryPolicy } from "@/hooks/api/authRecovery";
import type { HttpValidationError } from "@/types/api/types.gen";
import { type ApiQueryFailurePolicy, buildQueryFailureMeta, useApiQueryRuntime } from "./useApiQueryRuntime";

export type { ApiQueryFailurePolicy } from "./useApiQueryRuntime";

type ApiInfinitePageParam<TQueryKey extends QueryKey, TPageParam> = QueryFunctionContext<
  TQueryKey,
  TPageParam
>["pageParam"];

interface ApiInfiniteQueryOptions<
  TQueryFnData,
  TError = HttpValidationError,
  TData = InfiniteData<TQueryFnData>,
  TQueryKey extends QueryKey = QueryKey,
  TPageParam = unknown,
> extends Omit<UseInfiniteQueryOptions<TQueryFnData, TError, TData, TQueryKey, TPageParam>, "queryFn"> {
  queryFn: (pageParam: ApiInfinitePageParam<TQueryKey, TPageParam>, signal: AbortSignal) => Promise<TQueryFnData>;
  failurePolicy: ApiQueryFailurePolicy;
  authRecoveryPolicy: AuthRecoveryPolicy<TQueryFnData>;
}

export const useApiInfiniteQuery = <
  TQueryFnData,
  TError = HttpValidationError,
  TData = InfiniteData<TQueryFnData>,
  TQueryKey extends QueryKey = QueryKey,
  TPageParam = unknown,
>(
  options: ApiInfiniteQueryOptions<TQueryFnData, TError, TData, TQueryKey, TPageParam>,
): UseInfiniteQueryResult<TData, TError> => {
  const runtime = useApiQueryRuntime();
  const { queryFn, failurePolicy, authRecoveryPolicy, meta, retry, ...queryOptions } = options;

  return useInfiniteQuery<TQueryFnData, TError, TData, TQueryKey, TPageParam>({
    ...queryOptions,
    meta: buildQueryFailureMeta(meta, failurePolicy, runtime.notificationScope),
    queryFn: ({ pageParam, signal, queryKey }: QueryFunctionContext<TQueryKey, TPageParam>) =>
      runtime.execute((querySignal) => queryFn(pageParam, querySignal), signal, queryKey, authRecoveryPolicy),
    retry: retry ?? runtime.defaultRetry,
    retryDelay: runtime.retryDelay,
  });
};

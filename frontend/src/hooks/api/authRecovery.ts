import { hashKey, type QueryClient, type QueryKey } from "@tanstack/react-query";
import { normalizeApiError } from "@/hooks/api/apiError";
import type { AuthRecoveryService } from "@/hooks/auth/authRecoveryService";
import type { AuthRecoveryResult } from "@/hooks/auth/authRecoveryTypes";

export type AuthRecoveryPolicy<TData = unknown> =
  | { readonly mode: "disabled" }
  | { readonly mode: "authenticated-only" }
  | {
      readonly mode: "bootstrap-once";
      readonly resolve: (result: AuthRecoveryResult, originalError: unknown) => TData | PromiseLike<TData>;
    };

const bootstrapEpisodes = new WeakMap<QueryClient, Map<string, Promise<unknown>>>();

const executeWithPolicy = async <TData>(
  authRecoveryService: AuthRecoveryService,
  queryClient: QueryClient,
  request: () => Promise<TData>,
  authRecoveryPolicy: AuthRecoveryPolicy<TData>,
): Promise<TData> => {
  try {
    return await request();
  } catch (error) {
    if (authRecoveryPolicy.mode === "disabled") {
      throw error;
    }

    const normalizedError = normalizeApiError(error);
    if (normalizedError.kind !== "definite-auth") {
      throw error;
    }

    if (authRecoveryPolicy.mode === "authenticated-only") {
      if (!authRecoveryService.canRecover()) {
        throw error;
      }
      const recovery = await authRecoveryService.recover(queryClient);
      if (recovery.status === "recovered") {
        return request();
      }
      throw error;
    }

    const recovery = await authRecoveryService.recover(queryClient);
    return authRecoveryPolicy.resolve(recovery, error);
  }
};

const executeBootstrapEpisode = <TData>(
  authRecoveryService: AuthRecoveryService,
  queryClient: QueryClient,
  request: () => Promise<TData>,
  authRecoveryPolicy: Extract<AuthRecoveryPolicy<TData>, { readonly mode: "bootstrap-once" }>,
  queryKey: QueryKey,
): Promise<TData> => {
  const episodeKey = hashKey(queryKey);
  const episodes = bootstrapEpisodes.get(queryClient) ?? new Map<string, Promise<unknown>>();
  bootstrapEpisodes.set(queryClient, episodes);

  const existingEpisode = episodes.get(episodeKey);
  if (existingEpisode) {
    return existingEpisode as Promise<TData>;
  }

  let episodePromise: Promise<TData>;
  episodePromise = executeWithPolicy(authRecoveryService, queryClient, request, authRecoveryPolicy).finally(() => {
    if (episodes.get(episodeKey) === episodePromise) {
      episodes.delete(episodeKey);
    }
  });
  episodes.set(episodeKey, episodePromise);
  return episodePromise;
};

export const recoverAuthThenRetry = <TData>(
  authRecoveryService: AuthRecoveryService,
  queryClient: QueryClient,
  request: () => Promise<TData>,
  authRecoveryPolicy: AuthRecoveryPolicy<TData>,
  queryKey?: QueryKey,
): Promise<TData> => {
  if (authRecoveryPolicy.mode === "bootstrap-once") {
    if (!queryKey) {
      throw new Error("bootstrap-once auth recovery requires a query key");
    }
    return executeBootstrapEpisode(authRecoveryService, queryClient, request, authRecoveryPolicy, queryKey);
  }
  return executeWithPolicy(authRecoveryService, queryClient, request, authRecoveryPolicy);
};

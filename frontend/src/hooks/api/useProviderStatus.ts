import { CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import { getProviderStatusApiProvidersProviderIdStatusGet } from "@/types/api/sdk.gen";
import type { ProviderId } from "@/types/semantic-types.gen";
import { useApiQuery } from "./useApiQuery";

const POLL_INTERVAL_MS = 15_000;

interface UseProviderStatusOptions {
  enabled?: boolean;
  refetchIntervalMs?: number | false;
}

export const useProviderStatus = (
  providerId: ProviderId | null | undefined,
  options: UseProviderStatusOptions = {},
) => {
  const { enabled = true, refetchIntervalMs = POLL_INTERVAL_MS } = options;
  const queryEnabled = Boolean(providerId) && enabled;
  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: providerId ? CACHE_KEYS.PROVIDER_STATUS(providerId) : ["providers", "missing", "status"],
    queryFn: async () => {
      if (!providerId) {
        throw new Error("Provider ID is required");
      }
      const response = await getProviderStatusApiProvidersProviderIdStatusGet({
        client: apiClient,
        path: { provider_id: providerId },
      });
      return response.data;
    },
    enabled: queryEnabled,
    refetchInterval: queryEnabled ? refetchIntervalMs : false,
  });
};

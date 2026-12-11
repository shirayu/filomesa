import { CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import { getLlamaSwapConfigApiAdminProvidersProviderIdConfigGet } from "@/types/api/sdk.gen";
import type { ProviderId } from "@/types/semantic-types.gen";
import { useApiQuery } from "./useApiQuery";

interface UseLlamaSwapConfigOptions {
  enabled?: boolean;
}

export const useLlamaSwapConfig = (
  providerId: ProviderId | null | undefined,
  options: UseLlamaSwapConfigOptions = {},
) => {
  const { enabled = true } = options;
  const queryEnabled = Boolean(providerId) && enabled;

  return useApiQuery({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: providerId
      ? CACHE_KEYS.PROVIDER_LLAMA_SWAP_CONFIG(providerId)
      : ["providers", "missing", "llama-swap-config"],
    queryFn: async () => {
      if (!providerId) {
        throw new Error("Provider ID is required");
      }
      const response = await getLlamaSwapConfigApiAdminProvidersProviderIdConfigGet({
        client: apiClient,
        path: { provider_id: providerId },
      });
      return response.data;
    },
    enabled: queryEnabled,
    retry: false,
  });
};

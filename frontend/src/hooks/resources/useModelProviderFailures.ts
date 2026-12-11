import { useCallback, useRef, useState } from "react";
import { apiClient } from "@/lib/api-client";
import { listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet } from "@/types/api/sdk.gen";
import type { ModelLeaseProviderFailureResponse, ModelLeaseProviderFailureState } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

interface UseModelProviderFailuresResult {
  getProviderFailureState: (modelId: WireModelId) => ModelLeaseProviderFailureState | null;
  refreshProviderFailures: () => Promise<void>;
}

/**
 * Owns the read-only provider-control failure projection (GET
 * /api/models/leases/providers/failures), kept independent of lease
 * active/expired state per runtime-contract.json `provider_failure`.
 */
export const useModelProviderFailures = (): UseModelProviderFailuresResult => {
  const [providerFailures, setProviderFailures] = useState<ModelLeaseProviderFailureResponse[]>([]);
  const refreshGenerationRef = useRef(0);

  const getProviderFailureState = useCallback(
    (modelId: WireModelId): ModelLeaseProviderFailureState | null => {
      const providerFailure = providerFailures.find((failure) => failure.model_id === modelId);
      return providerFailure?.state ?? null;
    },
    [providerFailures],
  );

  const refreshProviderFailures = useCallback(async (): Promise<void> => {
    const refreshGeneration = ++refreshGenerationRef.current;
    try {
      const response = await listModelLeaseProviderFailuresApiModelsLeasesProvidersFailuresGet({ client: apiClient });
      if (refreshGeneration !== refreshGenerationRef.current) {
        return;
      }
      setProviderFailures(response.data?.failures ?? []);
    } catch {
      // A failed read leaves the previous provider-failure projection in
      // place; the next poll or focus/visibility reacquire will refresh it.
    }
  }, []);

  return { getProviderFailureState, refreshProviderFailures };
};

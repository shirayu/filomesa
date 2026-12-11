import { type RefObject, useCallback } from "react";
import { normalizeApiError } from "@/hooks/api/apiError";
import { apiClient } from "@/lib/api-client";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import { releaseAllModelLeasesApiModelsLeasesDelete } from "@/types/api/sdk.gen";
import type { ModelLeaseResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";

interface UseModelLeaseReleaseAllParams {
  leasesRef: RefObject<ModelLeaseResponse[]>;
  controlRevisionsRef: RefObject<Map<WireModelId, number>>;
  leaseIntentsRef: RefObject<Map<WireModelId, number>>;
  pendingLeaseModelsRef: RefObject<Set<WireModelId>>;
  operationGenerationRef: RefObject<Map<WireModelId, number>>;
  userLockedModelsRef: RefObject<Set<WireModelId>>;
  releaseSuppressedModelsRef: RefObject<Set<WireModelId>>;
  markModelMutation: (modelId: WireModelId) => number;
  setModelLoading: (modelId: WireModelId, isLoading: boolean) => void;
  refreshLeases: (targetModelId?: WireModelId | null) => Promise<ModelLeaseResponse[] | null>;
  handleError: (error: unknown, message: string) => void;
  t: TranslationFunction;
}

const confirmsRelease = (modelId: WireModelId, leases: ModelLeaseResponse[] | null): boolean =>
  leases !== null && !leases.some((lease) => lease.model_id === modelId);

const suppressCurrentOperations = (
  modelId: WireModelId,
  generationRef: RefObject<Map<WireModelId, number>>,
  userLockedModelsRef: RefObject<Set<WireModelId>>,
): void => {
  userLockedModelsRef.current.delete(modelId);
  generationRef.current.set(modelId, (generationRef.current.get(modelId) ?? 0) + 1);
};

export const useModelLeaseReleaseAll = ({
  leasesRef,
  controlRevisionsRef,
  leaseIntentsRef,
  pendingLeaseModelsRef,
  operationGenerationRef,
  userLockedModelsRef,
  releaseSuppressedModelsRef,
  markModelMutation,
  setModelLoading,
  refreshLeases,
  handleError,
  t,
}: UseModelLeaseReleaseAllParams) =>
  useCallback(
    async (modelId: WireModelId): Promise<"released" | "conflict" | "failed"> => {
      if (pendingLeaseModelsRef.current.has(modelId)) return "failed";
      const expectedControlRevision =
        controlRevisionsRef.current.get(modelId) ??
        leasesRef.current.find((lease) => lease.model_id === modelId)?.control_revision;
      if (expectedControlRevision === undefined) return "failed";
      markModelMutation(modelId);
      pendingLeaseModelsRef.current.add(modelId);
      setModelLoading(modelId, true);
      try {
        const response = await releaseAllModelLeasesApiModelsLeasesDelete({
          client: apiClient,
          body: { model_id: modelId, expected_control_revision: expectedControlRevision },
        });
        if (!response.data) return "failed";
        suppressCurrentOperations(modelId, operationGenerationRef, userLockedModelsRef);
        releaseSuppressedModelsRef.current.add(modelId);
        const leases = await refreshLeases(modelId);
        if (!confirmsRelease(modelId, leases)) return "failed";
        leaseIntentsRef.current.delete(modelId);
        crossTabEventService.publish({ type: CROSS_TAB_EVENT_TYPE.MODEL_LEASES_CHANGED, payload: { modelId } });
        return "released";
      } catch (error) {
        if (normalizeApiError(error).code === SERVER_ERROR_CODE.MODEL_LEASE_CONTROL_REVISION_CONFLICT) {
          await refreshLeases(modelId);
          return "conflict";
        }
        handleError(error, t("chat.models.releaseAllError", { model: modelId }));
        return "failed";
      } finally {
        pendingLeaseModelsRef.current.delete(modelId);
        setModelLoading(modelId, false);
      }
    },
    [
      controlRevisionsRef,
      handleError,
      leaseIntentsRef,
      leasesRef,
      markModelMutation,
      operationGenerationRef,
      pendingLeaseModelsRef,
      refreshLeases,
      releaseSuppressedModelsRef,
      setModelLoading,
      t,
      userLockedModelsRef,
    ],
  );

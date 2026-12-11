import type { Dispatch, RefObject, SetStateAction } from "react";
import { useCallback } from "react";
import type { ListModelLeasesResponse, ModelLeaseResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import { collectProjectionAcceptance } from "./modelLeaseProjectionAcceptance";
import type { LeaseIntentMap } from "./modelRuntimeOwner";

interface UseModelLeaseProjectionParams {
  controlRevisionsRef: RefObject<Map<WireModelId, number>>;
  latestMutationGenerationRef: RefObject<Map<WireModelId, number>>;
  leaseIntentsRef: RefObject<LeaseIntentMap>;
  releaseSuppressedModelsRef: RefObject<Set<WireModelId>>;
  setLeases: Dispatch<SetStateAction<ModelLeaseResponse[]>>;
}

export const useModelLeaseProjection = ({
  controlRevisionsRef,
  latestMutationGenerationRef,
  leaseIntentsRef,
  releaseSuppressedModelsRef,
  setLeases,
}: UseModelLeaseProjectionParams) =>
  useCallback(
    (
      projection: ListModelLeasesResponse,
      targetModelId: WireModelId | null,
      requestGeneration: number,
    ): ReadonlySet<WireModelId> => {
      const { responseModelIds, responseRevisions, acceptedModelIds } = collectProjectionAcceptance(
        projection,
        controlRevisionsRef.current,
        latestMutationGenerationRef.current,
        requestGeneration,
      );
      for (const modelId of acceptedModelIds) {
        const responseRevision = responseRevisions.get(modelId);
        if (responseRevision !== undefined) controlRevisionsRef.current.set(modelId, responseRevision);
      }

      setLeases((previous) => {
        if (acceptedModelIds.size === 0) return previous;
        if (targetModelId === null) {
          const retained = previous.filter(
            (lease) => !responseModelIds.has(lease.model_id) || !acceptedModelIds.has(lease.model_id),
          );
          return [...retained, ...projection.leases.filter((lease) => acceptedModelIds.has(lease.model_id))];
        }
        return [
          ...previous.filter((lease) => lease.model_id !== targetModelId || !acceptedModelIds.has(targetModelId)),
          ...projection.leases.filter(
            (lease) => lease.model_id === targetModelId && acceptedModelIds.has(targetModelId),
          ),
        ];
      });

      for (const modelId of acceptedModelIds) {
        const responseRevision = responseRevisions.get(modelId);
        const intentRevision = leaseIntentsRef.current.get(modelId);
        if (responseRevision !== undefined && intentRevision !== undefined && responseRevision > intentRevision) {
          leaseIntentsRef.current.delete(modelId);
          releaseSuppressedModelsRef.current.delete(modelId);
        }
      }
      return acceptedModelIds;
    },
    [controlRevisionsRef, latestMutationGenerationRef, leaseIntentsRef, releaseSuppressedModelsRef, setLeases],
  );

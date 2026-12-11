import type { ListModelLeasesResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import { isProjectionRevisionAccepted } from "./modelLeaseProjection";

export type ProjectionAcceptance = {
  responseModelIds: Set<WireModelId>;
  responseRevisions: Map<WireModelId, number>;
  acceptedModelIds: Set<WireModelId>;
};

export const collectProjectionAcceptance = (
  projection: ListModelLeasesResponse,
  knownRevisions: ReadonlyMap<WireModelId, number>,
  latestMutations: ReadonlyMap<WireModelId, number>,
  requestGeneration: number,
): ProjectionAcceptance => {
  const responseModelIds = new Set([
    ...projection.leases.map((lease) => lease.model_id),
    ...projection.controls.map((control) => control.model_id),
  ]);
  const responseRevisions = new Map(projection.controls.map((control) => [control.model_id, control.control_revision]));
  const acceptedModelIds = new Set<WireModelId>();
  for (const modelId of responseModelIds) {
    const responseRevision = responseRevisions.get(modelId);
    const knownRevision = knownRevisions.get(modelId);
    const latestMutation = latestMutations.get(modelId) ?? 0;
    if (isProjectionRevisionAccepted(responseRevision, knownRevision, latestMutation, requestGeneration)) {
      acceptedModelIds.add(modelId);
    }
  }
  return { responseModelIds, responseRevisions, acceptedModelIds };
};

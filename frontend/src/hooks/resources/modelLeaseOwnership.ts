import type { ModelLeaseResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { ModelLeaseOwnershipState } from "./modelControlContext";

export const ownershipStateFor = (
  leases: ModelLeaseResponse[],
  modelId: WireModelId,
  runtimeOwner: string,
): ModelLeaseOwnershipState => {
  const modelLeases = leases.filter((lease) => lease.model_id === modelId);
  const current = modelLeases.some((lease) => lease.owner_id === runtimeOwner);
  const other = modelLeases.some((lease) => lease.owner_id !== runtimeOwner);
  if (current && other) return "owned-by-current-and-other-tabs";
  if (current) return "owned-by-current-tab";
  if (other) return "owned-by-other-tabs";
  return "unlocked";
};

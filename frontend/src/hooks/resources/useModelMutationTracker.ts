import type { WireModelId } from "@/types/semantic-types.gen";

export const markModelMutation = (
  leaseMutationGenerationRef: { current: number },
  latestModelMutationGenerationRef: { current: Map<WireModelId, number> },
  modelId: WireModelId,
): number => {
  leaseMutationGenerationRef.current += 1;
  latestModelMutationGenerationRef.current.set(modelId, leaseMutationGenerationRef.current);
  return leaseMutationGenerationRef.current;
};

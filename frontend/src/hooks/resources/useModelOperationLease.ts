import { useCallback, useRef } from "react";
import type { ModelLeaseResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { ModelState } from "./modelControlContext";

interface UseModelOperationLeaseParams {
  getModelState: (modelId: WireModelId) => ModelState;
  loadModel: (modelId: WireModelId) => Promise<boolean>;
  acquireLease: (modelId: WireModelId) => Promise<{ lease: ModelLeaseResponse; acquired: boolean } | null>;
  releaseLease: (modelId: WireModelId, lease: ModelLeaseResponse) => Promise<void>;
  getOperationGeneration: (modelId: WireModelId) => number;
  shouldKeepLease: (modelId: WireModelId) => boolean;
}

interface OperationState {
  count: number;
  leaseResult: { lease: ModelLeaseResponse; acquired: boolean } | null;
  acquiring: Promise<{ lease: ModelLeaseResponse; acquired: boolean } | null> | null;
}

export class ModelLeaseUnavailableError extends Error {
  constructor(modelId: WireModelId) {
    super(`Unable to protect model from unloading: ${modelId}`);
    this.name = "ModelLeaseUnavailableError";
  }
}

const requireOperationLease = async (
  modelId: WireModelId,
  generation: number,
  state: OperationState,
  generations: Map<number, OperationState>,
  getOperationGeneration: UseModelOperationLeaseParams["getOperationGeneration"],
  shouldKeepLease: UseModelOperationLeaseParams["shouldKeepLease"],
  acquireLease: UseModelOperationLeaseParams["acquireLease"],
  releaseLease: UseModelOperationLeaseParams["releaseLease"],
): Promise<void> => {
  state.acquiring ??= acquireLease(modelId).then((result) => {
    state.leaseResult = result;
    return result;
  });
  const leaseResult = await state.acquiring;
  if (generation !== getOperationGeneration(modelId)) {
    const anotherOperationNeedsLease = [...generations.values()].some(
      (otherState) => otherState !== state && otherState.count > 0,
    );
    if (leaseResult?.acquired && !anotherOperationNeedsLease && !shouldKeepLease(modelId)) {
      await releaseLease(modelId, leaseResult.lease);
      state.leaseResult = { lease: leaseResult.lease, acquired: false };
    }
    return;
  }
  if (!leaseResult) throw new ModelLeaseUnavailableError(modelId);
};

const finishOperation = async (
  modelId: WireModelId,
  generation: number,
  state: OperationState,
  generations: Map<number, OperationState>,
  operations: Map<WireModelId, Map<number, OperationState>>,
  getOperationGeneration: UseModelOperationLeaseParams["getOperationGeneration"],
  shouldKeepLease: UseModelOperationLeaseParams["shouldKeepLease"],
  releaseLease: UseModelOperationLeaseParams["releaseLease"],
): Promise<void> => {
  state.count -= 1;
  if (state.count !== 0) return;
  generations.delete(generation);
  if (generations.size === 0) operations.delete(modelId);
  const isCurrent = generation === getOperationGeneration(modelId);
  if (state.leaseResult?.acquired && isCurrent && !shouldKeepLease(modelId)) {
    await releaseLease(modelId, state.leaseResult.lease);
  }
};

export const useModelOperationLease = ({
  getModelState,
  loadModel,
  acquireLease,
  releaseLease,
  getOperationGeneration,
  shouldKeepLease,
}: UseModelOperationLeaseParams) => {
  const operationsRef = useRef(new Map<WireModelId, Map<number, OperationState>>());

  return useCallback(
    async <T>(
      modelId: WireModelId,
      operation: () => Promise<T>,
      options: { startIfStopped?: boolean } = {},
    ): Promise<T> => {
      if (!getModelState(modelId).isOn && options.startIfStopped !== false && !(await loadModel(modelId))) {
        throw new ModelLeaseUnavailableError(modelId);
      }
      const generation = getOperationGeneration(modelId);
      const generations = operationsRef.current.get(modelId) ?? new Map();
      const state = generations.get(generation) ?? { count: 0, leaseResult: null, acquiring: null };
      state.count += 1;
      generations.set(generation, state);
      operationsRef.current.set(modelId, generations);
      try {
        if (!state.leaseResult) {
          await requireOperationLease(
            modelId,
            generation,
            state,
            generations,
            getOperationGeneration,
            shouldKeepLease,
            acquireLease,
            releaseLease,
          );
        }
        return await operation();
      } finally {
        await finishOperation(
          modelId,
          generation,
          state,
          generations,
          operationsRef.current,
          getOperationGeneration,
          shouldKeepLease,
          releaseLease,
        );
      }
    },
    // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
    [acquireLease, getModelState, getOperationGeneration, loadModel, releaseLease, shouldKeepLease],
  );
};

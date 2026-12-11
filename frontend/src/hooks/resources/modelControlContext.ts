import { createContext, useContext } from "react";
import type { ModelLeaseProviderFailureState } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

export interface ModelState {
  isOn: boolean;
  isLocked: boolean;
  ownershipState: ModelLeaseOwnershipState;
  isLoading: boolean;
  providerFailureState: ModelLeaseProviderFailureState | null;
}

export type ModelLeaseOwnershipState =
  | "unlocked"
  | "owned-by-current-tab"
  | "owned-by-other-tabs"
  | "owned-by-current-and-other-tabs";

export interface ModelStates {
  [modelId: WireModelId]: ModelState;
}

export const DEFAULT_MODEL_STATE: ModelState = {
  isOn: false,
  isLocked: false,
  ownershipState: "unlocked",
  isLoading: false,
  providerFailureState: null,
};

export interface ModelControlContextValue {
  getModelState: (modelId: WireModelId) => ModelState;
  toggleModelPower: (modelId: WireModelId, onModelLoaded?: () => void) => Promise<void>;
  acquireModelLease: (modelId: WireModelId) => Promise<void>;
  releaseCurrentTabModelLease: (modelId: WireModelId) => Promise<void>;
  releaseAllModelLeases: (modelId: WireModelId) => Promise<"released" | "conflict" | "failed">;
  syncWithRunningModels: (runningModels: Set<WireModelId>) => void;
  runWithModelLease: <T>(
    modelId: WireModelId,
    operation: () => Promise<T>,
    options?: { startIfStopped?: boolean },
  ) => Promise<T>;
}

export const ModelControlContext = createContext<ModelControlContextValue | null>(null);

export const useModelControl = () => {
  const context = useContext(ModelControlContext);
  if (context === null) {
    throw new Error("useModelControl must be used within ModelControlProvider");
  }
  return context;
};

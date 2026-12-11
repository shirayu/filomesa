import { useMemo } from "react";
import { DEFAULT_MODEL_STATE } from "@/hooks/resources/modelControlContext";
import { useModelControl } from "@/hooks/resources/useModelControl";
import { useModels } from "@/hooks/resources/useModels";
import type { ModelResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

const NO_DECISION_MODELS: ModelResponse[] = [];

export const useChatModelsState = () => {
  const {
    availableModels,
    decisionModels = NO_DECISION_MODELS,
    selectedModel,
    isLoadingModels,
    selectModel,
    runningModels,
    refreshModels,
    availability,
    partialErrors,
    queryError,
    hasReceivedData,
  } = useModels();
  const {
    getModelState,
    toggleModelPower,
    acquireModelLease,
    releaseCurrentTabModelLease,
    releaseAllModelLeases,
    syncWithRunningModels,
    runWithModelLease: runWithActiveModelLease,
  } = useModelControl();

  const sortedModels = useMemo(
    () =>
      [...availableModels].sort((a, b) => {
        const nameA = a.name || a.id;
        const nameB = b.name || b.id;
        return nameA.localeCompare(nameB);
      }),
    [availableModels],
  );

  const sortedDecisionModels = useMemo(
    () =>
      [...decisionModels].sort((a, b) => {
        const nameA = a.name || a.id;
        const nameB = b.name || b.id;
        return nameA.localeCompare(nameB);
      }),
    [decisionModels],
  );

  const modelState = selectedModel ? getModelState(selectedModel) : DEFAULT_MODEL_STATE;
  const runWithModelLease =
    availableModels.find((model) => model.id === selectedModel)?.supports_model_management === false
      ? undefined
      : runWithActiveModelLease;

  const lockedModels = useMemo(
    () =>
      new Set<WireModelId>(sortedModels.filter((model) => getModelState(model.id).isLocked).map((model) => model.id)),
    [sortedModels, getModelState],
  );

  return {
    availableModels,
    decisionModels,
    selectedModel,
    isLoadingModels,
    selectModel,
    runningModels,
    refreshModels,
    getModelState,
    toggleModelPower,
    acquireModelLease,
    releaseCurrentTabModelLease,
    releaseAllModelLeases,
    syncWithRunningModels,
    runWithModelLease,
    sortedModels,
    sortedDecisionModels,
    modelState,
    lockedModels,
    availability,
    partialErrors,
    queryError,
    hasReceivedData,
  };
};

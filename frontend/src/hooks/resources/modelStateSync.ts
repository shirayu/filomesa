import type { WireModelId } from "@/types/semantic-types.gen";
import { parseWireModelId } from "@/types/semantic-types.gen";
import { DEFAULT_MODEL_STATE, type ModelStates } from "./modelControlContext";

export const syncModelStates = (previous: ModelStates, runningModels: Set<WireModelId>): ModelStates => {
  const nextStates = { ...previous };
  let hasChanges = false;

  for (const modelId of new Set([...Object.keys(nextStates).map(parseWireModelId), ...runningModels])) {
    const currentState = nextStates[modelId] || DEFAULT_MODEL_STATE;
    const nextIsOn = runningModels.has(modelId);
    if (currentState.isOn === nextIsOn) continue;
    nextStates[modelId] = { ...currentState, isOn: nextIsOn };
    hasChanges = true;
  }

  return hasChanges ? nextStates : previous;
};

import type { Dispatch, SetStateAction } from "react";
import type { WireModelId } from "@/types/semantic-types.gen";
import { DEFAULT_MODEL_STATE, type ModelStates } from "./modelControlContext";

export const setModelLoadingState = (
  setModelStates: Dispatch<SetStateAction<ModelStates>>,
  modelId: WireModelId,
  isLoading: boolean,
) => {
  setModelStates((previous) => ({
    ...previous,
    [modelId]: { ...(previous[modelId] || DEFAULT_MODEL_STATE), isLoading },
  }));
};

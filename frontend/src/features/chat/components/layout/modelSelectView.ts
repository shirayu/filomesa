import type { ModelResponse, ModelSetting } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import type { ModelStatusState } from "./ModelStartupStatus";

const MODEL_SELECT_CONTENT_ROW_CHROME_CH = 12;
const MODEL_SELECT_CONTENT_MIN_WIDTH_CH = 28;

export const getModelDisplay = (
  model: ModelResponse | undefined,
  modelId: WireModelId | null,
  modelPreference: ModelSetting | null | undefined,
): string => {
  if (modelPreference?.alias) return modelPreference.alias;
  if (model?.name) return `${model.name} (${modelId})`;
  return modelId ? `${modelId}` : "";
};

export const getContentWidthCh = (models: ModelResponse[]): number => {
  const longestLabelLength = models.reduce((max, model) => {
    const label = getModelDisplay(model, model.id, null);
    return Math.max(max, label.length);
  }, 0);
  return Math.max(MODEL_SELECT_CONTENT_MIN_WIDTH_CH, longestLabelLength + MODEL_SELECT_CONTENT_ROW_CHROME_CH);
};

export const isTriggerDisabled = (
  isLoadingModels: boolean,
  sortedModels: ModelResponse[],
  allowEmptySelection: boolean,
  selectedModel: WireModelId | null,
): boolean => isLoadingModels || (!allowEmptySelection && (!selectedModel || sortedModels.length === 0));

/** Status shown for a model: starting wins, then an observed upstream pause, then running versus stopped. */
export const resolveModelStatusState = (flags: {
  isStarting: boolean;
  isPaused: boolean;
  isRunning: boolean;
}): ModelStatusState => {
  if (flags.isStarting) return "starting";
  if (flags.isPaused) return "paused";
  return flags.isRunning ? "running" : "stopped";
};

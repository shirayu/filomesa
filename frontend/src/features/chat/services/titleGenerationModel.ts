import type { ChatTitleGenerationSettings, ModelResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

type TitleModelSetting = Pick<
  ChatTitleGenerationSettings,
  "title_generation_model_enabled" | "title_generation_model_id"
>;

export const resolveTitleGenerationModel = (
  setting: TitleModelSetting,
  selectedChatModel: WireModelId | null,
): WireModelId | null =>
  setting.title_generation_model_enabled ? (setting.title_generation_model_id ?? null) : selectedChatModel;

const titleModelManagementSupport = (
  modelId: WireModelId | null,
  models: readonly Pick<ModelResponse, "id" | "supports_model_management">[],
): boolean | undefined =>
  modelId ? models.find((model) => model.id === modelId)?.supports_model_management : undefined;

type TitleModelLeaseRunner = <T>(modelId: WireModelId, operation: () => Promise<T>) => Promise<T>;

export const resolveTitleModelLeaseRunner = (
  modelId: WireModelId | null,
  models: readonly Pick<ModelResponse, "id" | "supports_model_management">[],
  runWithModelLease: TitleModelLeaseRunner | undefined,
): TitleModelLeaseRunner | undefined =>
  titleModelManagementSupport(modelId, models) === false ? undefined : runWithModelLease;

export const requireTitleGenerationModel = (
  setting: TitleModelSetting,
  selectedChatModel: WireModelId | null,
): WireModelId => {
  const model = resolveTitleGenerationModel(setting, selectedChatModel);
  if (model) return model;
  if (setting.title_generation_model_enabled) {
    throw new Error("A dedicated title generation model is enabled but no model is configured");
  }
  throw new Error("No model is selected for title generation");
};

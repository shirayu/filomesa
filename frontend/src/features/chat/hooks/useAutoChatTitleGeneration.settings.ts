import { useModelControl } from "@/hooks/resources/useModelControl";
import { useModels } from "@/hooks/resources/useModels";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { ChatTitleGenerationSettings, ModelCapabilities } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import { resolveTitleGenerationModel, resolveTitleModelLeaseRunner } from "../services/titleGenerationModel";
import { resolveTitleModelCapabilities } from "../services/titleModelCapabilities";

const DEFAULTS = USER_SETTING_DEFAULTS.settings.chat.title_generation;

export const resolveAutoTitleSettings = (setting: ChatTitleGenerationSettings) => ({
  autoTitleGenerationEnabled: setting.auto_title_generation_enabled ?? DEFAULTS.auto_title_generation_enabled,
  titlePrompt: setting.auto_title_generation_prompt ?? DEFAULTS.auto_title_generation_prompt,
  titleGenerationMediaEnabled: setting.title_generation_media_enabled ?? DEFAULTS.title_generation_media_enabled,
  titleGenerationContextMaxChars:
    setting.title_generation_context_max_chars ?? DEFAULTS.title_generation_context_max_chars,
  titleGenerationModelEnabled: setting.title_generation_model_enabled ?? DEFAULTS.title_generation_model_enabled,
  titleGenerationModelId: setting.title_generation_model_id ?? DEFAULTS.title_generation_model_id,
});

export const useAutoTitleModel = ({
  enabled,
  modelId,
  selectedModel,
  modelCapabilities,
}: {
  enabled: boolean;
  modelId: WireModelId | null;
  selectedModel: WireModelId | null;
  modelCapabilities?: ModelCapabilities;
}) => {
  const { availableModels } = useModels();
  const { runWithModelLease } = useModelControl();
  const titleModel = resolveTitleGenerationModel(
    { title_generation_model_enabled: enabled, title_generation_model_id: modelId },
    selectedModel,
  );
  const titleModelCapabilities =
    resolveTitleModelCapabilities(availableModels.find((model) => model.id === titleModel)) ??
    (titleModel === selectedModel ? modelCapabilities : undefined);
  const titleModelLeaseRunner = resolveTitleModelLeaseRunner(titleModel, availableModels, runWithModelLease);
  return { titleModel, titleModelCapabilities, titleModelLeaseRunner };
};

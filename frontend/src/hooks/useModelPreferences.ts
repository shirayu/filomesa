import { useCallback, useMemo } from "react";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { useUserSetting } from "@/hooks/useUserSetting";
import type {
  ModelLabelDefinition,
  ModelLabelGroupDefinition,
  ModelSetting,
  ModelSettingUpdate,
} from "@/types/api/types.gen";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import { compareModelLabels } from "@/utils/modelLabels";

const isModelLabelDefinition = (value: unknown): value is ModelLabelDefinition => {
  return value !== null && typeof value === "object" && "label_id" in value && "name" in value;
};

const isModelLabelGroupDefinition = (value: unknown): value is ModelLabelGroupDefinition => {
  return value !== null && typeof value === "object" && "group_id" in value && "name" in value;
};

export const useModelPreferences = () => {
  const { setting, reloadSetting } = useUserSetting();
  const { updateModelUserMetadata } = useSettingMutations();

  const modelPreferences = useMemo(() => {
    return setting.model_preferences || {};
  }, [setting.model_preferences]);
  const modelLabelDefinitions = useMemo<ModelLabelDefinition[]>(() => {
    const definitions = Object.values(setting.model_label_definitions || {}).filter(isModelLabelDefinition);
    return definitions.sort(compareModelLabels);
  }, [setting.model_label_definitions]);
  const modelLabelGroupDefinitions = useMemo<ModelLabelGroupDefinition[]>(() => {
    const definitions = Object.values(setting.model_label_group_definitions || {}).filter(isModelLabelGroupDefinition);
    return definitions.sort((a, b) => a.name.localeCompare(b.name) || a.group_id.localeCompare(b.group_id));
  }, [setting.model_label_group_definitions]);

  const getModelPreference = useCallback(
    (modelAnnotationKey: ModelAnnotationKey): ModelSetting | null => {
      return modelPreferences[modelAnnotationKey] || null;
    },
    [modelPreferences],
  );

  const updateModelPreference = async (modelAnnotationKey: ModelAnnotationKey, modelPref: ModelSettingUpdate) => {
    const updatedPreferences = {
      ...modelPreferences,
      [modelAnnotationKey]: modelPref,
    };

    await updateModelUserMetadata({
      model_preferences: updatedPreferences,
    });
  };

  return {
    modelPreferences,
    modelLabelDefinitions,
    modelLabelGroupDefinitions,
    getModelPreference,
    updateModelPreference,
    reloadModelLabelDefinitions: reloadSetting,
  };
};

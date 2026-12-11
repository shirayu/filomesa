import { useEffect } from "react";
import { DefaultValueHint, SettingsGroup, settingsDefaultShown } from "@/components/layout/body";
import type { VisualCategory } from "@/constants/visual-categories";
import type { ContextWindowOverride } from "@/types/api/types.gen";
import { trustedTokenCount, trustedWireModelId } from "@/types/semantic-types.gen";
import { DEFAULT_MODEL_SELECTOR_SETTINGS, type ModelSelectorSettings } from "@/utils/modelMeta";
import { ContextWindowOverrideListEditor, validateContextWindowOverrides } from "./ContextWindowOverrideListEditor";

interface ModelSelectorSettingsProps {
  dirtyFields?: {
    contextWindowOverrides?: boolean[];
  };
  settings: ModelSelectorSettings;
  category: VisualCategory;
  onChange: (settings: ModelSelectorSettings) => void;
  onHasErrors: (hasErrors: boolean) => void;
  t: (key: string) => string;
}

export const ModelSelectorSettingsSection = ({
  dirtyFields = {},
  settings,
  category,
  onChange,
  onHasErrors,
  t,
}: ModelSelectorSettingsProps) => {
  const contextWindowOverrideErrors = validateContextWindowOverrides(settings.contextWindowOverrides);
  const hasErrors = contextWindowOverrideErrors.some((e) => e !== null);
  useEffect(() => {
    onHasErrors(hasErrors);
  }, [hasErrors, onHasErrors]);

  const updateContextWindowOverride = (index: number, override: ContextWindowOverride) => {
    const next = [...settings.contextWindowOverrides];
    next[index] = override;
    onChange({ ...settings, contextWindowOverrides: next });
  };

  const removeContextWindowOverride = (index: number) => {
    const next = settings.contextWindowOverrides.filter((_, i) => i !== index);
    onChange({ ...settings, contextWindowOverrides: next });
  };

  const addContextWindowOverride = () => {
    onChange({
      ...settings,
      contextWindowOverrides: [
        ...settings.contextWindowOverrides,
        { model_id: trustedWireModelId(""), context_window_tokens: trustedTokenCount(0) },
      ],
    });
  };

  return (
    <SettingsGroup title={t("settings.groups.modelSelector")} category={category}>
      {/* The shipped default list is compared by length, so the default count comes from the shipped settings. */}
      <ContextWindowOverrideListEditor
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULT_MODEL_SELECTOR_SETTINGS.contextWindowOverrides.length}
            currentValue={settings.contextWindowOverrides.length}
            defaultLabel={t("settings.defaults.noOverrides")}
            onReset={() =>
              onChange({
                ...settings,
                contextWindowOverrides: [...DEFAULT_MODEL_SELECTOR_SETTINGS.contextWindowOverrides],
              })
            }
          />,
        )}
        value={{
          overrides: settings.contextWindowOverrides,
          errors: contextWindowOverrideErrors,
          dirty: dirtyFields.contextWindowOverrides?.some(Boolean),
          dirtyItems: dirtyFields.contextWindowOverrides,
        }}
        actions={{
          onUpdate: updateContextWindowOverride,
          onRemove: removeContextWindowOverride,
          onAdd: addContextWindowOverride,
        }}
        t={t}
      />
    </SettingsGroup>
  );
};

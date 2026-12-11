import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultShown,
  settingsDirtyControlData,
  settingsDirtyFieldClassName,
} from "@/components/layout/body";
import { ModelSelect, useModelSelectorState } from "@/components/model-selector";
import { Checkbox } from "@/components/ui/checkbox";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { useModelControl } from "@/hooks/resources/useModelControl";
import { useModels } from "@/hooks/resources/useModels";
import { useModelPreferences } from "@/hooks/useModelPreferences";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { WireModelId } from "@/types/semantic-types.gen";

const DEFAULTS = USER_SETTING_DEFAULTS.settings.chat.title_generation;

const NOOP_SHOW_MOBILE_PANEL = () => {};

type Props = {
  enabled: boolean;
  modelId: WireModelId | null;
  onEnabledChange: (enabled: boolean) => void;
  onModelChange: (modelId: WireModelId | null) => void;
  dirtyFields: Record<string, boolean>;
  category: VisualCategory;
};

export const TitleGenerationModelSettings = ({
  enabled,
  modelId,
  onEnabledChange,
  onModelChange,
  dirtyFields,
  category,
}: Props) => {
  const { t } = useTranslation();
  const { availableModels, isLoadingModels, runningModels } = useModels();
  const { getModelState } = useModelControl();
  const { getModelPreference } = useModelPreferences();
  const sortedModels = useMemo(
    () =>
      [...availableModels].sort((a, b) => {
        const aLabel = a.name ? `${a.name} ${a.id}` : a.id;
        const bLabel = b.name ? `${b.name} ${b.id}` : b.id;
        return aLabel.localeCompare(bLabel);
      }),
    [availableModels],
  );
  const selectedModel = sortedModels.some((model) => model.id === modelId) ? modelId : null;
  const {
    isModelSelectOpen,
    modelFilter,
    setModelFilter,
    effectiveSettings,
    displayedModels,
    filteredModels,
    modelGroups,
    hasVisibleMatches,
    modelFilterInputRef,
    desktopSelectTriggerRef,
    collapsedGroups,
    handleToggleGroup,
    stopModelFilterKeyPropagation,
    handleSelectOpenChange,
  } = useModelSelectorState({
    sortedModels,
    selectedModel,
    runningModels,
    getModelPreference,
    onSelectModel: onModelChange,
    mobileIntegration: { onShowMobilePanel: NOOP_SHOW_MOBILE_PANEL },
    t,
  });
  const modelFilterInput = (
    <ClearableSearchInput
      ref={modelFilterInputRef}
      value={modelFilter}
      onValueChange={setModelFilter}
      placeholder={t("chat.models.filterPlaceholder")}
      onKeyDownCapture={stopModelFilterKeyPropagation}
      onKeyUpCapture={stopModelFilterKeyPropagation}
      onKeyDown={stopModelFilterKeyPropagation}
      onPointerDown={(event) => event.stopPropagation()}
    />
  );
  const lockedModels = new Set<WireModelId>();
  for (const model of sortedModels) {
    if (getModelState(model.id).isLocked) lockedModels.add(model.id);
  }

  return (
    <SettingsGroup title={t("userSettings.groups.titleGenerationModel")} category={category}>
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULTS.title_generation_model_enabled}
            currentValue={enabled}
            onReset={() => onEnabledChange(DEFAULTS.title_generation_model_enabled)}
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields["title_generation.title_generation_model_enabled"])}
        label={
          <Label htmlFor="title-generation-model-enabled">{t("userSettings.fields.titleGenerationModelEnabled")}</Label>
        }
        control={
          <Checkbox
            id="title-generation-model-enabled"
            checked={enabled}
            disabled={!modelId}
            onCheckedChange={(checked) => onEnabledChange(checked === true)}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["title_generation.title_generation_model_enabled"]),
            )}
            {...settingsDirtyControlData(Boolean(dirtyFields["title_generation.title_generation_model_enabled"]))}
          />
        }
      />
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULTS.title_generation_model_id}
            currentValue={modelId}
            onReset={() => onModelChange(DEFAULTS.title_generation_model_id)}
          />,
        )}
        dirty={Boolean(dirtyFields["title_generation.title_generation_model_id"])}
        label={<Label htmlFor="title-generation-model-select">{t("userSettings.fields.titleGenerationModel")}</Label>}
        control={
          <div id="title-generation-model-select">
            <ModelSelect
              modelData={{
                selectedModel,
                sortedModels: displayedModels,
                visibleModels: filteredModels,
                modelStatus: { runningModels, lockedModels },
                modelLabelDefinitions: [],
                isLoadingModels,
                hasCatalogModels: sortedModels.length > 0,
              }}
              filterView={{ modelFilter, modelFilterInput, hasVisibleMatches }}
              groupingView={{
                modelGroups,
                groupingMode: effectiveSettings.groupingMode,
                collapsedGroups,
                onToggleGroup: handleToggleGroup,
              }}
              selectionControl={{
                openState: isModelSelectOpen,
                handleModelValueChange: onModelChange,
                handleSelectOpenChange,
                selectTriggerRef: desktopSelectTriggerRef,
                allowEmptySelection: true,
              }}
              annotations={{ getModelPreference }}
              contentClassName="max-h-[70vh] w-auto max-w-[calc(100vw-2rem)] md:min-w-[260px]"
              t={t}
            />
          </div>
        }
      />
    </SettingsGroup>
  );
};

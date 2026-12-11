import { useCallback, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { useOptionalUserSetting } from "@/hooks/useUserSetting";
import type { ChatModelGroupingMode, ModelLabelDefinition } from "@/types/api/types.gen";
import { type ChatModelViewPatch, type ChatModelViewSettings, fromApiChatModelView } from "@/utils/modelMeta";
import {
  DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
  type ModelRunningFilter,
  type ModelSelectorFilterSortState,
} from "@/utils/modelSelectorView";

const GROUPING_MODE_CYCLE: ChatModelGroupingMode[] = ["none", "provider", "family"];

function getGroupingLabel(mode: ChatModelGroupingMode, t: (key: string) => string): string {
  if (mode === "provider") return t("chat.models.groupingProvider");
  if (mode === "family") return t("chat.models.groupingFamily");
  return t("chat.models.groupingNone");
}

function getGroupingValueLabel(mode: ChatModelGroupingMode, t: (key: string) => string): string {
  if (mode === "provider") return t("chat.models.groupingValueProvider");
  if (mode === "family") return t("chat.models.groupingValueFamily");
  return t("chat.models.groupingValueNone");
}

function readLabelDefinitions(preferenceValue: unknown): ModelLabelDefinition[] {
  if (!preferenceValue || typeof preferenceValue !== "object") return [];
  return Object.values(preferenceValue).filter((value): value is ModelLabelDefinition => {
    return (
      value !== null &&
      typeof value === "object" &&
      "label_id" in value &&
      typeof value.label_id === "string" &&
      "name" in value &&
      typeof value.name === "string"
    );
  });
}

export function useModelSettings(t: (key: string) => string) {
  const { t: translate } = useTranslation();
  const { setting, enqueueChatModelViewPatch } = useOptionalUserSetting();
  const { updateChatSetting } = useSettingMutations();
  const { handleError } = useApiErrorHandler("settings");
  const serverSettings = useMemo(
    () => fromApiChatModelView(setting.settings.chat.chat_model_view),
    [setting.settings.chat.chat_model_view],
  );
  const enqueueSettings = useCallback(
    (patch: ChatModelViewPatch) => {
      enqueueChatModelViewPatch(patch, updateChatSetting, (error) => {
        const operationMessage = translate("userSettings.messages.saveError");
        handleError(error, operationMessage, "chat-model-view-save");
      });
    },
    [enqueueChatModelViewPatch, handleError, translate, updateChatSetting],
  );

  const optimisticSettings: ChatModelViewSettings = serverSettings;
  const currentFilterSortState = optimisticSettings.filterSortState;
  const isPinMarkedModelsFirstEnabled = optimisticSettings.pinFavoriteModelsFirst;
  const isFilterActive =
    currentFilterSortState.capabilityFilter !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.capabilityFilter ||
    currentFilterSortState.runningFilter !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.runningFilter ||
    currentFilterSortState.sizeRange.minBytes !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sizeRange.minBytes ||
    currentFilterSortState.sizeRange.maxBytes !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sizeRange.maxBytes ||
    currentFilterSortState.includeUnknownSize !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.includeUnknownSize ||
    currentFilterSortState.favoriteFilter !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.favoriteFilter ||
    currentFilterSortState.providerId !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.providerId ||
    currentFilterSortState.labelFilterMode !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.labelFilterMode ||
    currentFilterSortState.labelId !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.labelId;
  const isSortActive = currentFilterSortState.sortMode !== DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sortMode;

  const updateFilterSortState = useCallback(
    (patch: Partial<Omit<ModelSelectorFilterSortState, "version">>) => {
      enqueueSettings({ filterSortState: patch });
    },
    [enqueueSettings],
  );

  const setRunningFilter = useCallback(
    (value: ModelRunningFilter) => updateFilterSortState({ runningFilter: value }),
    [updateFilterSortState],
  );
  const groupingModeLabel = getGroupingLabel(optimisticSettings.groupingMode, t);
  const groupingModeValueLabel = getGroupingValueLabel(optimisticSettings.groupingMode, t);
  const storedGroupingMode = optimisticSettings.groupingMode === "none" ? null : optimisticSettings.groupingMode;
  const groupButtonTitle =
    storedGroupingMode !== null ? `${groupingModeLabel} — ${t("chat.models.groupingResetHint")}` : groupingModeLabel;
  const modelLabelDefinitions = useMemo(
    () => readLabelDefinitions(setting.model_label_definitions),
    [setting.model_label_definitions],
  );

  return {
    effectiveSettings: optimisticSettings,
    storedGroupingMode,
    setStoredGroupingMode: (groupingMode: ChatModelGroupingMode) => enqueueSettings({ groupingMode }),
    removeStoredGroupingMode: () => enqueueSettings({ groupingMode: "none" }),
    isPinMarkedModelsFirstEnabled,
    setStoredPinMarkedModelsFirst: (enabled: boolean) => enqueueSettings({ pinFavoriteModelsFirst: enabled }),
    setRunningFilter,
    currentFilterSortState,
    setFilterSortState: updateFilterSortState,
    modelLabelDefinitions,
    isFilterActive,
    isSortActive,
    groupingModeValueLabel,
    groupButtonTitle,
    GROUPING_MODE_CYCLE,
  };
}

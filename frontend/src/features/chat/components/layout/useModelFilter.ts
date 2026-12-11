import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type { ModelLabelDefinition, ModelResponse, ModelSetting } from "@/types/api/types.gen";
import type { ModelAnnotationKey, WireModelId } from "@/types/semantic-types.gen";
import { groupModels } from "@/utils/modelGrouping";
import type { ChatModelViewSettings } from "@/utils/modelMeta";
import {
  applyModelSelectorView,
  buildModelSelectorFacets,
  DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
  type ModelSelectorFilterSortState,
} from "@/utils/modelSelectorView";

export interface ModelCatalogProps {
  sortedModels: ModelResponse[];
  runningModels: Set<WireModelId>;
  modelLabelDefinitions: ModelLabelDefinition[];
  getModelPreference: (modelAnnotationKey: ModelAnnotationKey) => ModelSetting | null | undefined;
}

type UseModelFilterProps = {
  modelCatalog: ModelCatalogProps;
  selectedModel: WireModelId | null;
  modelFilter: string;
  isPinMarkedModelsFirstEnabled: boolean;
  currentFilterSortState: ModelSelectorFilterSortState;
  effectiveSettings: ChatModelViewSettings;
};

export function useModelFilter({
  modelCatalog,
  selectedModel,
  modelFilter,
  effectiveSettings,
  isPinMarkedModelsFirstEnabled,
  currentFilterSortState,
}: UseModelFilterProps) {
  const { sortedModels, runningModels, modelLabelDefinitions, getModelPreference } = modelCatalog;
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set());

  const displayedModels = useMemo(
    () =>
      applyModelSelectorView({
        models: sortedModels,
        filterText: "",
        settings: effectiveSettings,
        state: {
          ...DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE,
          sortMode: currentFilterSortState.sortMode,
        },
        runningModels,
        getModelPreference,
        labelDefinitions: modelLabelDefinitions,
        pinFavoritesFirst: isPinMarkedModelsFirstEnabled,
      }),
    [
      sortedModels,
      effectiveSettings,
      currentFilterSortState,
      runningModels,
      getModelPreference,
      modelLabelDefinitions,
      isPinMarkedModelsFirstEnabled,
    ],
  );

  const filteredModels = useMemo(
    () =>
      applyModelSelectorView({
        models: sortedModels,
        filterText: modelFilter,
        settings: effectiveSettings,
        state: currentFilterSortState,
        runningModels,
        getModelPreference,
        labelDefinitions: modelLabelDefinitions,
        pinFavoritesFirst: isPinMarkedModelsFirstEnabled,
      }),
    [
      sortedModels,
      modelFilter,
      effectiveSettings,
      currentFilterSortState,
      runningModels,
      getModelPreference,
      modelLabelDefinitions,
      isPinMarkedModelsFirstEnabled,
    ],
  );

  const modelFacets = useMemo(
    () => buildModelSelectorFacets(sortedModels, getModelPreference, modelLabelDefinitions),
    [sortedModels, getModelPreference, modelLabelDefinitions],
  );

  const modelGroups = useMemo(
    () => groupModels(filteredModels, effectiveSettings.groupingMode),
    [filteredModels, effectiveSettings.groupingMode],
  );

  const isGroupingActive = effectiveSettings.groupingMode !== "none";

  const previousGroupStateRef = useRef<{ groupKeys: string; selectedGroupKey: string | null }>({
    groupKeys: "",
    selectedGroupKey: null,
  });
  useEffect(() => {
    if (!isGroupingActive) {
      setCollapsedGroups((previous) => (previous.size === 0 ? previous : new Set()));
      return;
    }
    const groupKeys = modelGroups.map((g) => g.key).join(",");
    const selectedGroupKey = modelGroups.find((g) => g.models.some((m) => m.id === selectedModel))?.key ?? null;
    const previousGroupState = previousGroupStateRef.current;
    const groupKeysChanged = previousGroupState.groupKeys !== groupKeys;
    const selectedGroupBecameAvailable =
      previousGroupState.groupKeys === groupKeys &&
      previousGroupState.selectedGroupKey === null &&
      selectedGroupKey !== null;
    previousGroupStateRef.current = { groupKeys, selectedGroupKey };

    if (!groupKeysChanged && !selectedGroupBecameAvailable) return;
    if (selectedGroupBecameAvailable) {
      setCollapsedGroups((previous) => {
        if (selectedGroupKey === null || !previous.has(selectedGroupKey)) return previous;
        const next = new Set(previous);
        next.delete(selectedGroupKey);
        return next;
      });
      return;
    }
    setCollapsedGroups(new Set(modelGroups.map((g) => g.key).filter((k) => k !== selectedGroupKey)));
  }, [modelGroups, isGroupingActive, selectedModel]);

  // Expand all groups when filter text is active so results are never hidden.
  useEffect(() => {
    if (modelFilter.trim()) {
      setCollapsedGroups((previous) => (previous.size === 0 ? previous : new Set()));
    }
  }, [modelFilter]);

  const handleToggleGroup = useCallback((groupKey: string) => {
    setCollapsedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(groupKey)) next.delete(groupKey);
      else next.add(groupKey);
      return next;
    });
  }, []);

  const areAllExpanded = modelGroups.length > 0 && collapsedGroups.size === 0;

  const handleToggleAllCollapse = useCallback(() => {
    if (areAllExpanded) {
      setCollapsedGroups(new Set(modelGroups.map((g) => g.key)));
    } else {
      setCollapsedGroups(new Set());
    }
  }, [areAllExpanded, modelGroups]);

  return {
    displayedModels,
    filteredModels,
    modelFacets,
    modelGroups,
    isGroupingActive,
    collapsedGroups,
    areAllExpanded,
    handleToggleGroup,
    handleToggleAllCollapse,
  };
}

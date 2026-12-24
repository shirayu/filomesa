import { useCallback, useEffect, useRef, useState } from "react";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { MODEL_SELECTOR_GROUP_LONG_PRESS_DURATION_MS } from "@/constants/ui";
import { useLatestRef } from "@/hooks/useLatestRef";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import type { ModelSelectorStateInput, ModelSelectorStateResult } from "@/types/modelSelector";
import type { ModelAnnotationKey, WireModelId } from "@/types/semantic-types.gen";
import { useModelFilter } from "./useModelFilter";
import { useModelSettings } from "./useModelSettings";

export function useModelSelectorState({
  sortedModels,
  selectedModel,
  runningModels,
  getModelPreference,
  onSelectModel,
  mobileIntegration,
  t,
}: ModelSelectorStateInput): ModelSelectorStateResult {
  const { onRegisterModelSelectToggle, onShowMobilePanel } = mobileIntegration;
  const isDesktopViewport = useMediaQuery(MEDIA_QUERIES.md);
  const [isModelSelectOpen, setIsModelSelectOpen] = useState(false);
  const [favoriteSnapshot, setFavoriteSnapshot] = useState<Map<ModelAnnotationKey, boolean> | null>(null);
  const [modelFilter, setModelFilter] = useState("");

  const modelFilterInputRef = useRef<HTMLInputElement>(null);
  const mobileSelectTriggerRef = useRef<HTMLButtonElement>(null);
  const desktopSelectTriggerRef = useRef<HTMLButtonElement>(null);
  const groupLongPressTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const {
    effectiveSettings,
    storedGroupingMode,
    setStoredGroupingMode,
    removeStoredGroupingMode,
    isPinMarkedModelsFirstEnabled,
    setStoredPinMarkedModelsFirst,
    setRunningFilter,
    currentFilterSortState,
    setFilterSortState,
    modelLabelDefinitions,
    isFilterActive,
    isSortActive,
    groupingModeValueLabel,
    groupButtonTitle,
    GROUPING_MODE_CYCLE,
  } = useModelSettings(t);

  const getModelPreferenceForView = useCallback(
    (modelAnnotationKey: ModelAnnotationKey) => {
      const preference = getModelPreference(modelAnnotationKey);
      const favorite = favoriteSnapshot?.get(modelAnnotationKey);
      if (favorite === undefined) return preference;
      if (preference) return { ...preference, favorite };
      return favorite ? { favorite } : preference;
    },
    [favoriteSnapshot, getModelPreference],
  );

  const {
    displayedModels,
    filteredModels,
    modelFacets,
    modelGroups,
    isGroupingActive,
    collapsedGroups,
    areAllExpanded,
    handleToggleGroup,
    handleToggleAllCollapse,
  } = useModelFilter({
    modelCatalog: {
      sortedModels,
      runningModels,
      modelLabelDefinitions,
      getModelPreference: getModelPreferenceForView,
    },
    selectedModel,
    modelFilter,
    effectiveSettings,
    isPinMarkedModelsFirstEnabled,
    currentFilterSortState,
  });

  const isModelSelectOpenRef = useLatestRef(isModelSelectOpen);
  const isDesktopViewportRef = useLatestRef(isDesktopViewport);

  // biome-ignore lint/correctness/useExhaustiveDependencies: isDesktopViewport is the reset trigger, not a value read in the body
  useEffect(() => {
    setIsModelSelectOpen(false);
  }, [isDesktopViewport]);

  const handleToggleModelSelect = useCallback(() => {
    const nextOpenState = !isModelSelectOpenRef.current;
    if (!isDesktopViewportRef.current && nextOpenState) {
      onShowMobilePanel();
    }
    setIsModelSelectOpen(nextOpenState);
  }, [onShowMobilePanel, isDesktopViewportRef, isModelSelectOpenRef]);

  useEffect(() => {
    onRegisterModelSelectToggle?.(handleToggleModelSelect);
  }, [handleToggleModelSelect, onRegisterModelSelectToggle]);

  const stopModelFilterKeyPropagation = useCallback((event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "F4") return;
    event.stopPropagation();
  }, []);

  const handleModelValueChange = useCallback(
    (modelId: WireModelId) => {
      onSelectModel(modelId);
    },
    [onSelectModel],
  );

  const handleSelectOpenChange = useCallback(
    (open: boolean) => {
      setFavoriteSnapshot(
        open
          ? new Map(
              sortedModels.map((model) => [
                model.canonical_model_key,
                getModelPreference(model.canonical_model_key)?.favorite === true,
              ]),
            )
          : null,
      );
      setIsModelSelectOpen(open);
      if (open) {
        setModelFilter("");
        if (typeof window !== "undefined") {
          // lint: timer-lifecycle-exempt - legacy site, migrate to useTimeoutScheduler in the timer-lifecycle follow-up
          window.setTimeout(() => {
            modelFilterInputRef.current?.focus();
          }, 0);
        }
      }
    },
    [sortedModels, getModelPreference],
  );

  const handleGroupingCycle = useCallback(() => {
    const currentGroupingMode = effectiveSettings.groupingMode;
    const currentIndex = GROUPING_MODE_CYCLE.indexOf(currentGroupingMode);
    const nextMode = GROUPING_MODE_CYCLE[(currentIndex + 1) % GROUPING_MODE_CYCLE.length];
    setStoredGroupingMode(nextMode);
  }, [effectiveSettings.groupingMode, setStoredGroupingMode, GROUPING_MODE_CYCLE]);

  const handleGroupLongPressStart = useCallback(() => {
    if (storedGroupingMode === null) return;
    // lint: timer-lifecycle-exempt - legacy site, migrate to useTimeoutScheduler in the timer-lifecycle follow-up
    groupLongPressTimerRef.current = setTimeout(() => {
      removeStoredGroupingMode();
    }, MODEL_SELECTOR_GROUP_LONG_PRESS_DURATION_MS);
  }, [storedGroupingMode, removeStoredGroupingMode]);

  const handleGroupLongPressEnd = useCallback(() => {
    if (groupLongPressTimerRef.current) {
      clearTimeout(groupLongPressTimerRef.current);
      groupLongPressTimerRef.current = null;
    }
  }, []);

  useEffect(() => handleGroupLongPressEnd, [handleGroupLongPressEnd]);

  return {
    isModelSelectOpen,
    isDesktopViewport,
    modelFilter,
    setModelFilter,
    isPinMarkedModelsFirstEnabled,
    setStoredPinMarkedModelsFirst,
    setRunningFilter,
    currentFilterSortState,
    setFilterSortState,
    modelLabelDefinitions,
    isFilterActive,
    isSortActive,
    effectiveSettings,
    displayedModels,
    filteredModels,
    modelFacets,
    modelGroups,
    hasVisibleMatches: filteredModels.length > 0,
    groupingModeValueLabel,
    groupButtonTitle,
    modelFilterInputRef,
    mobileSelectTriggerRef,
    desktopSelectTriggerRef,
    collapsedGroups,
    isGroupingActive,
    areAllExpanded,
    handleToggleGroup,
    handleToggleAllCollapse,
    stopModelFilterKeyPropagation,
    handleModelValueChange,
    handleSelectOpenChange,
    handleGroupingCycle,
    handleGroupLongPressStart,
    handleGroupLongPressEnd,
  };
}

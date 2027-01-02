import { useModelLibraryLinkRenderer } from "@/components/model-selector";
import { useLoadingModels, usePausedModels } from "@/hooks/resources/useRunningModels";
import type { ChatModelGroupingMode } from "@/types/api/types.gen";
import { ChatHeaderModelFilterBar } from "./ChatHeaderModelSelector.filterBar";
import type { ChatHeaderModelSelectorProps } from "./ChatHeaderModelSelector.types";
import { ConversationKindSwitchDialog } from "./ConversationKindSwitchDialog";
import { ModelCatalogStatus } from "./ModelCatalogStatus";
import { ModelControls } from "./ModelControls";
import { ModelSelect } from "./ModelSelect";
import { ReleaseAllModelLeasesDialog } from "./ReleaseAllModelLeasesDialog";
import { useModelSelectorState } from "./useModelSelectorState";
import { useReleaseAllModelLeases } from "./useReleaseAllModelLeases";

export const ChatHeaderModelSelector = ({
  modelSelection,
  modelAnnotations,
  runtimeControls,
  catalogStatus,
  chrome,
}: ChatHeaderModelSelectorProps) => {
  const { slots, t, toggleRegistration, mobilePanel } = chrome;
  const renderModelLibraryLink = useModelLibraryLinkRenderer();
  const modelMemoTrigger = slots?.modelMemoTrigger;
  const onRegisterModelSelectToggle = toggleRegistration?.onRegisterModelSelectToggle;
  const { sortedModels, selectedModel, isLoadingModels, onSelectModel, runningModels, lockedModels, kindSwitch } =
    modelSelection;
  const { getModelPreference, modelLabelDefinitions, onSaveModelAnnotation, onReloadModelLabelDefinitions } =
    modelAnnotations;
  const {
    modelState,
    onToggleModelPower,
    onAcquireModelLease,
    onReleaseCurrentTabModelLease,
    onReleaseAllModelLeases,
    onRefreshModels,
  } = runtimeControls;
  const loadingModels = useLoadingModels();
  const pausedModels = usePausedModels();
  const selectedStartup = selectedModel === null ? undefined : loadingModels.get(selectedModel);
  const selectedModelConfig = sortedModels.find((model) => model.id === selectedModel);
  const supportsModelManagement = selectedModelConfig?.supports_model_management === true;
  const {
    targetModelId: releaseAllTargetModelId,
    loading: releaseAllLoading,
    conflict: releaseAllConflict,
    request: requestReleaseAllModelLeases,
    confirm: confirmReleaseAllModelLeases,
    close: closeReleaseAllModelLeases,
  } = useReleaseAllModelLeases(selectedModel, onReleaseAllModelLeases);
  const {
    isModelSelectOpen,
    isDesktopViewport,
    modelFilter,
    setModelFilter,
    isPinMarkedModelsFirstEnabled,
    setStoredPinMarkedModelsFirst,
    setRunningFilter,
    currentFilterSortState,
    setFilterSortState,
    modelFacets,
    isFilterActive,
    isSortActive,
    effectiveSettings,
    displayedModels,
    filteredModels,
    modelGroups,
    hasVisibleMatches,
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
  } = useModelSelectorState({
    sortedModels,
    selectedModel,
    runningModels,
    getModelPreference,
    onSelectModel,
    mobileIntegration: { onRegisterModelSelectToggle, onShowMobilePanel: mobilePanel.onShow },
    t,
  });

  const selectorGroupingMode: ChatModelGroupingMode = effectiveSettings.groupingMode;
  const isSelectorGroupingActive = selectorGroupingMode !== "none";
  const modelFilterInput = (
    <ChatHeaderModelFilterBar
      modelLibraryLink={renderModelLibraryLink?.(() => handleSelectOpenChange(false), t("navigation.models"))}
      input={{ modelFilterInputRef, modelFilter, setModelFilter, stopModelFilterKeyPropagation }}
      favorite={{ isPinMarkedModelsFirstEnabled, setStoredPinMarkedModelsFirst }}
      grouping={{
        selectorGroupingMode,
        isSelectorGroupingActive,
        groupButtonTitle,
        groupingModeValueLabel,
        interaction: { handleGroupLongPressStart, handleGroupLongPressEnd, handleGroupingCycle },
        collapse: { areAllExpanded, isGroupingActive, handleToggleAllCollapse },
      }}
      options={{
        currentFilterSortState,
        modelFacets,
        isFilterActive,
        isSortActive,
        setRunningFilter,
        setFilterSortState,
      }}
      t={t}
    />
  );

  const modelSelectSharedProps = {
    modelData: {
      selectedModel,
      sortedModels: displayedModels,
      visibleModels: filteredModels,
      modelStatus: { runningModels, loadingModels, pausedModels, lockedModels },
      modelLabelDefinitions,
      isLoadingModels,
      hasCatalogModels: sortedModels.length > 0,
    },
    filterView: {
      modelFilter,
      modelFilterInput,
      hasVisibleMatches,
    },
    groupingView: {
      modelGroups,
      groupingMode: selectorGroupingMode,
      isPinMarkedModelsFirst: isPinMarkedModelsFirstEnabled,
      collapsedGroups,
      onToggleGroup: handleToggleGroup,
    },
    annotations: {
      getModelPreference,
      onSaveModelAnnotation,
      onReloadLabelDefinitions: onReloadModelLabelDefinitions,
    },
    t,
  };

  const modelControlsSharedProps = {
    modelMemoTrigger,
    runtimeControls: {
      modelState,
      onToggleModelPower,
      onAcquireModelLease,
      onReleaseCurrentTabModelLease,
      onRequestReleaseAllModelLeases: requestReleaseAllModelLeases,
      onRefreshModels,
    },
    selectedModel,
    isLoadingModels,
    t,
    supportsModelManagement,
    startup: selectedStartup,
  };

  const catalogStatusElement = (
    <ModelCatalogStatus
      hasReceivedData={catalogStatus.hasReceivedData}
      hasModels={sortedModels.length > 0}
      queryError={catalogStatus.queryError}
      availability={catalogStatus.availability}
      onRefresh={onRefreshModels}
      canConfigureProviders={catalogStatus.canConfigureProviders}
      t={t}
    />
  );

  return (
    <>
      <div className="md:hidden w-full">
        {mobilePanel.isVisible ? (
          <div className="flex flex-col gap-2">
            <div className="flex flex-col gap-2">
              <ModelSelect
                {...modelSelectSharedProps}
                selectionControl={{
                  handleModelValueChange,
                  handleSelectOpenChange,
                  selectTriggerRef: mobileSelectTriggerRef,
                  openState: !isDesktopViewport && mobilePanel.isVisible ? isModelSelectOpen : false,
                  allowEmptySelection: true,
                }}
                contentClassName="max-h-[70vh] max-w-[calc(100vw-2rem)]"
              />
              {catalogStatusElement}
            </div>
            <ModelControls {...modelControlsSharedProps} />
          </div>
        ) : null}
      </div>

      <div className="hidden md:flex md:min-w-0 md:flex-1 md:gap-3 md:flex-row md:flex-wrap md:items-center w-full">
        <div className="flex min-w-0 flex-1 items-center gap-2 md:min-w-[260px]">
          <div className="w-full min-w-0 flex-1">
            <ModelSelect
              {...modelSelectSharedProps}
              selectionControl={{
                handleModelValueChange,
                handleSelectOpenChange,
                selectTriggerRef: desktopSelectTriggerRef,
                openState: isDesktopViewport || !mobilePanel.isVisible ? isModelSelectOpen : false,
                allowEmptySelection: true,
              }}
              contentClassName="max-h-[70vh] min-w-[260px] max-w-[calc(100vw-2rem)]"
            />
            {catalogStatusElement}
          </div>
        </div>
        <ModelControls {...modelControlsSharedProps} />
      </div>

      <ConversationKindSwitchDialog kindSwitch={kindSwitch} t={t} />
      <ReleaseAllModelLeasesDialog
        modelId={releaseAllTargetModelId}
        models={sortedModels}
        loading={releaseAllLoading}
        conflict={releaseAllConflict}
        onConfirm={() => void confirmReleaseAllModelLeases()}
        onClose={closeReleaseAllModelLeases}
        t={t}
      />
    </>
  );
};

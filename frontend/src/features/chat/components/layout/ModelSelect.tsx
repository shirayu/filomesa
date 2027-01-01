import { useMemo, useState, type MouseEvent } from "react";
import { Link } from "react-router";
import { VList } from "virtua";
import { Popover, PopoverContent } from "@/components/ui/popover";
import { ROUTES } from "@/constants/routes.gen";
import type { LoadingModels } from "@/hooks/resources/runningModelsFrame";
import { cn } from "@/lib/utils";
import type { ModelLabelDefinition, ModelResponse } from "@/types/api/types.gen";
import type { ModelSelectAnnotationsProps, ModelSelectProps } from "@/types/modelSelector";
import type { ModelAnnotationKey, ModelLabelId, WireModelId } from "@/types/semantic-types.gen";
import { MODEL_CAPABILITY_KEYS } from "@/utils/modelCapabilityPresentation";
import type { ModelGroup } from "@/utils/modelGrouping";
import { ModelSelectTriggerButton } from "./ModelSelectTriggerButton";
import { ModelSelectStickyGroupHeader, ModelSelectVirtualRow } from "./ModelSelectVirtualRow";
import { flattenModelSelectRows, type ModelSelectRow } from "./modelSelectRows";
import { getContentWidthCh, getModelDisplay, isTriggerDisabled, resolveModelStatusState } from "./modelSelectView";
import { useModelSelectVirtualization } from "./useModelSelectVirtualization";

const NO_LOADING_MODELS: LoadingModels = new Map();
const NO_PAUSED_MODELS: ReadonlySet<WireModelId> = new Set();
const MODEL_SELECT_SSR_ROW_COUNT = 20;

export type {
  ModelSelectAnnotationsProps,
  ModelSelectDataProps,
  ModelSelectFilterViewProps,
  ModelSelectGroupingViewProps,
  ModelSelectSelectionControlProps,
  ModelSelectStatusProps,
} from "@/types/modelSelector";

const ActiveStickyGroupHeader = ({
  activeGroupKey,
  rows,
  onToggleGroup,
}: {
  activeGroupKey: string | null;
  rows: ModelSelectRow[];
  onToggleGroup?: (groupKey: string) => void;
}) => {
  const activeGroup = rows.find(
    (row): row is Extract<ModelSelectRow, { kind: "group-header" }> =>
      row.kind === "group-header" && row.groupKey === activeGroupKey,
  );
  if (!activeGroup) return null;
  return <ModelSelectStickyGroupHeader row={activeGroup} onToggleGroup={onToggleGroup} />;
};

const createSelectedFavoriteToggle = (
  model: ModelResponse | undefined,
  save: ModelSelectAnnotationsProps["onSaveModelAnnotation"],
) => (model && save ? (favorite: boolean) => save(model.canonical_model_key, { favorite }) : undefined);

export const ModelSelect = ({
  modelData,
  filterView,
  groupingView,
  selectionControl,
  annotations,
  contentClassName,
  t,
}: ModelSelectProps) => {
  const { selectedModel, sortedModels, visibleModels, modelStatus, isLoadingModels } = modelData;
  const hasCatalogModels = modelData.hasCatalogModels ?? sortedModels.length > 0;
  const { runningModels, lockedModels } = modelStatus;
  const loadingModels = modelStatus.loadingModels ?? NO_LOADING_MODELS;
  const pausedModels = modelStatus.pausedModels ?? NO_PAUSED_MODELS;
  const modelLabelDefinitions = modelData.modelLabelDefinitions ?? [];
  const { modelFilter, modelFilterInput, hasVisibleMatches } = filterView;
  const { modelGroups, groupingMode, isPinMarkedModelsFirst, collapsedGroups, onToggleGroup } = groupingView;
  const {
    openState,
    handleModelValueChange,
    handleSelectOpenChange,
    selectTriggerRef,
    allowEmptySelection = false,
  } = selectionControl;
  const { getModelPreference, onSaveModelAnnotation, onReloadLabelDefinitions } = annotations;
  const createFavoriteSnapshot = () =>
    new Map(
      sortedModels.map((model) => [
        model.canonical_model_key,
        getModelPreference(model.canonical_model_key)?.favorite === true,
      ]),
    );
  const [favoriteSnapshot, setFavoriteSnapshot] = useState<Map<ModelAnnotationKey, boolean> | null>(() =>
    openState ? createFavoriteSnapshot() : null,
  );
  const handlePopoverOpenChange = (open: boolean) => {
    setFavoriteSnapshot(open ? createFavoriteSnapshot() : null);
    handleSelectOpenChange(open);
  };
  const effectiveGroups = useMemo<ModelGroup[]>(
    () => modelGroups ?? [{ key: "", label: "", models: visibleModels }],
    [modelGroups, visibleModels],
  );
  const capabilitySlotKeys = MODEL_CAPABILITY_KEYS.filter((capability) =>
    sortedModels.some((model) => model.capabilities?.[capability] === "supported"),
  );
  const showGroupHeaders = groupingMode !== undefined && groupingMode !== "none";
  const selectedModelObj = sortedModels.find((model) => model.id === selectedModel);
  const selectedModelPref = selectedModelObj ? getModelPreference(selectedModelObj.canonical_model_key) : null;
  const selectedFavoriteToggle = createSelectedFavoriteToggle(selectedModelObj, onSaveModelAnnotation);
  const selectedModelDisplay = getModelDisplay(selectedModelObj, selectedModel, selectedModelPref);
  const selectedStatusState = resolveModelStatusState({
    isStarting: selectedModel !== null && loadingModels.has(selectedModel),
    isPaused: selectedModel !== null && pausedModels.has(selectedModel),
    isRunning: selectedModel !== null && runningModels.has(selectedModel),
  });
  const isDisabled = isTriggerDisabled(isLoadingModels, sortedModels, allowEmptySelection, selectedModel);
  const labelsById = new Map<ModelLabelId, ModelLabelDefinition>(
    modelLabelDefinitions.map((definition) => [definition.label_id, definition]),
  );
  const rows = useMemo(
    () =>
      flattenModelSelectRows({
        groups: effectiveGroups,
        showGroupHeaders,
        collapsedGroups: collapsedGroups ?? new Set<string>(),
        pinMarkedModelsFirst: isPinMarkedModelsFirst === true,
        hasVisibleMatches,
        isFavorite: (model) =>
          favoriteSnapshot?.get(model.canonical_model_key) ??
          getModelPreference(model.canonical_model_key)?.favorite === true,
      }),
    [
      effectiveGroups,
      showGroupHeaders,
      collapsedGroups,
      isPinMarkedModelsFirst,
      hasVisibleMatches,
      getModelPreference,
      favoriteSnapshot,
    ],
  );
  const { activeGroupKey, handleListKeyDown, rowSequenceKey, updateActiveGroup, vListRef } =
    useModelSelectVirtualization(rows);
  // Sized from the full unfiltered model list so the popover width stays stable while the user filters.
  const contentWidthCh = getContentWidthCh(sortedModels);
  const handleOpenModelLibrary = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    handlePopoverOpenChange(false);
  };
  return (
    <Popover open={openState} onOpenChange={handlePopoverOpenChange}>
      <ModelSelectTriggerButton
        selectTriggerRef={selectTriggerRef}
        openState={openState}
        isDisabled={isDisabled}
        selectedModelPref={selectedModelPref}
        selectedModelObj={selectedModelObj}
        selectedStatusState={selectedStatusState}
        selectedModelDisplay={selectedModelDisplay}
        isLoadingModels={isLoadingModels}
        onToggleFavorite={selectedFavoriteToggle}
        t={t}
      />
      {openState ? (
        <PopoverContent
          className={cn(
            "relative flex max-h-[80vh] max-w-full flex-col p-0 max-md:!w-[calc(100vw-2rem)]",
            contentClassName,
          )}
          data-testid="popover-content"
          style={{ width: `${contentWidthCh}ch` }}
          align="start"
          onKeyDown={(event) => {
            if (event.target instanceof HTMLInputElement) {
              event.stopPropagation();
            }
          }}
        >
          {hasCatalogModels ? (
            <div className="border-b border-border bg-popover px-2 py-2 max-md:px-1">
              <div data-testid="model-select-filter-input">{modelFilterInput}</div>
            </div>
          ) : null}
          <div className="relative h-[min(60vh,32rem)] min-h-0 flex-none">
            <VList
              key={rowSequenceKey}
              ref={vListRef}
              data={rows}
              ssrCount={Math.min(rows.length, MODEL_SELECT_SSR_ROW_COUNT)}
              className="model-select-scrollbar h-full overflow-y-auto p-1 pt-2"
              data-testid="model-select-scroll-owner"
              onKeyDown={handleListKeyDown}
              onScroll={updateActiveGroup}
            >
              {(row) => (
                <div
                  key={row.key}
                  data-testid="model-select-virtual-row"
                  data-model-select-row-key={row.key}
                  data-row-kind={row.kind}
                  className={row.kind === "model" ? "min-w-0 border-b-2 border-border/60" : undefined}
                >
                  <ModelSelectVirtualRow
                    row={row}
                    display={{
                      labelsById,
                      runningModels,
                      loadingModels,
                      pausedModels,
                      lockedModels,
                      capabilitySlotKeys,
                      modelFilter,
                      selectedModel,
                      isEmptyModelList: !hasCatalogModels,
                    }}
                    annotation={{
                      getModelPreference,
                      modelLabelDefinitions,
                      onSaveModelAnnotation,
                      onReloadLabelDefinitions,
                    }}
                    actions={{
                      onToggleGroup,
                      onToggleFavorite: (modelAnnotationKey, favorite) =>
                        onSaveModelAnnotation?.(modelAnnotationKey, { favorite }),
                      onSelect: (modelId) => {
                        handleModelValueChange(modelId);
                        handlePopoverOpenChange(false);
                      },
                      t,
                    }}
                  />
                </div>
              )}
            </VList>
            {showGroupHeaders ? (
              <ActiveStickyGroupHeader activeGroupKey={activeGroupKey} rows={rows} onToggleGroup={onToggleGroup} />
            ) : null}
          </div>
          <div className="border-t border-border px-3 py-2">
            <Link
              to={ROUTES.MODELS_ROOT}
              onClick={handleOpenModelLibrary}
              className="block rounded-sm px-2 py-1.5 text-sm text-muted-foreground hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {t("navigation.models")}
            </Link>
          </div>
        </PopoverContent>
      ) : null}
    </Popover>
  );
};

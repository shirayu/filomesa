import { SlidersHorizontal, X } from "lucide-react";
import {
  ModelCapabilityAnyDisplay,
  ModelCapabilityDisplay,
  ModelReasoningDisplay,
} from "@/components/ModelCapabilityDisplay";
import { ModelLabelInlineContent } from "@/components/ModelLabelDisplay";
import { Button } from "@/components/ui/button";
import { Popover, PopoverCloseButton, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { trustedModelLabelId, trustedProviderId } from "@/types/semantic-types.gen";
import {
  CAPABILITY_FILTER_VALUES,
  type ModelCapabilityFilter,
  type ModelFavoriteFilter,
} from "@/utils/modelSelectorStorage";
import type {
  ModelRunningFilter,
  ModelSelectorFacetOption,
  ModelSelectorFilterSortState,
  ModelSelectorLabelFacetOption,
} from "@/utils/modelSelectorView";
import { DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE } from "@/utils/modelSelectorView";
import { ModelSelectorChoiceGroup, type ModelSelectorChoiceOption } from "./ModelSelectorChoiceGroup";
import { ModelSizeRangeFilter } from "./ModelSizeRangeFilter";
import { buildActiveFilterChips } from "./modelFilterChips";

interface ModelFilterPopoverProps {
  currentFilterSortState: ModelSelectorFilterSortState;
  modelFacets: {
    providers: ModelSelectorFacetOption[];
    labels: ModelSelectorLabelFacetOption[];
  };
  isFilterActive: boolean;
  setRunningFilter: (value: ModelRunningFilter) => void;
  setFilterSortState: (patch: Partial<Omit<ModelSelectorFilterSortState, "version">>) => void;
  t: (key: string) => string;
}

/**
 * UI-only sentinel for the provider facet choice group.
 *
 * The persisted filter state expresses "all providers" as `provider: null`
 * (see ModelSelectorFilterSortState in modelSelectorStorage); the sentinel
 * exists only because a radio-style choice group needs a concrete string
 * value. Provider facet keys are intentionally unbranded display strings
 * (see providerKey in modelSelectorView), so a branded union would not add
 * safety here; instead the null <-> sentinel round trip is confined to the
 * two boundary helpers below and the value never reaches state or storage.
 * A dunder literal cannot collide with a real provider key.
 */
const ALL_VALUE = "__all__" as const;

const toProviderChoiceValue = (provider: string | null): string => provider ?? ALL_VALUE;

const fromProviderChoiceValue = (value: string) => (value === ALL_VALUE ? null : trustedProviderId(value));

const FILTER_RESET_PATCH = {
  capabilityFilter: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.capabilityFilter,
  runningFilter: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.runningFilter,
  sizeRange: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.sizeRange,
  includeUnknownSize: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.includeUnknownSize,
  favoriteFilter: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.favoriteFilter,
  providerId: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.providerId,
  labelFilterMode: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.labelFilterMode,
  labelId: DEFAULT_MODEL_SELECTOR_FILTER_SORT_STATE.labelId,
} satisfies Partial<Omit<ModelSelectorFilterSortState, "version">>;

export const ModelFilterPopover = ({
  currentFilterSortState,
  modelFacets,
  isFilterActive,
  setRunningFilter,
  setFilterSortState,
  t,
}: ModelFilterPopoverProps) => {
  const selectedLabelFacet =
    currentFilterSortState.labelFilterMode === "specific"
      ? modelFacets.labels.find((option) => option.value === currentFilterSortState.labelId)
      : undefined;
  const activeChips = buildActiveFilterChips({
    state: currentFilterSortState,
    facets: modelFacets,
    setRunningFilter,
    setFilterSortState,
    t,
  });
  const capabilityOptions: ModelSelectorChoiceOption<ModelCapabilityFilter>[] = CAPABILITY_FILTER_VALUES.map(
    (value) => ({
      value,
      label:
        value === "all"
          ? (isSelected) => <ModelCapabilityAnyDisplay active={isSelected} t={t} />
          : value === "reasoning_enabled"
            ? (isSelected) => (
                <ModelReasoningDisplay
                  support="supported"
                  t={t}
                  display={{ label: t("chat.models.reasoningEnabled"), variant: "option", active: isSelected }}
                />
              )
            : (isSelected) => <ModelCapabilityDisplay capability={value} variant="option" active={isSelected} t={t} />,
    }),
  );
  const labelOptions: ModelSelectorChoiceOption[] = [
    { value: "all", label: t("chat.models.labelAll") },
    { value: "any", label: t("chat.models.labelAny") },
    { value: "none", label: t("chat.models.labelNone") },
    ...modelFacets.labels.map((option) => ({
      value: option.value,
      label: option.labelDefinition ? (
        <span className="inline-flex items-center gap-1">
          <ModelLabelInlineContent label={option.labelDefinition} />
        </span>
      ) : (
        option.label
      ),
    })),
  ];
  const providerOptions: ModelSelectorChoiceOption[] = [
    { value: ALL_VALUE, label: t("chat.models.providerAll") },
    ...modelFacets.providers,
  ];
  const runningOptions: ModelSelectorChoiceOption<ModelRunningFilter>[] = [
    { value: "all", label: t("chat.models.runningAll") },
    { value: "running", label: t("chat.models.runningRunning") },
    { value: "stopped", label: t("chat.models.runningStopped") },
  ];
  const favoriteOptions: ModelSelectorChoiceOption<ModelFavoriteFilter>[] = [
    { value: "all", label: t("chat.models.favoriteAll") },
    { value: "favorite", label: t("chat.models.favoriteOnly") },
  ];

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          className={isFilterActive ? "bg-info text-info-foreground hover:bg-info/80" : undefined}
          aria-label={t("chat.models.filterOptions")}
          title={t("chat.models.filterOptions")}
          onPointerDown={(event) => event.stopPropagation()}
          onClick={(event) => event.stopPropagation()}
        >
          <SlidersHorizontal className="h-4 w-4" />
        </Button>
      </PopoverTrigger>
      <PopoverContent
        className="w-96 max-w-[calc(100vw-2rem)] space-y-3 p-3"
        data-testid="popover-content"
        onPointerDown={(event) => event.stopPropagation()}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-3 pr-8">
          <span className="text-sm font-medium text-foreground">{t("chat.models.filterOptions")}</span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-xs"
            disabled={!isFilterActive}
            onClick={() => setFilterSortState(FILTER_RESET_PATCH)}
          >
            {t("chat.models.clearFilters")}
          </Button>
        </div>
        <PopoverCloseButton closeLabel={t("common.actions.close")} />
        <div className="rounded-md bg-muted/40 p-2">
          {activeChips.length > 0 ? (
            <div className="flex flex-wrap gap-1.5">
              {activeChips.map((chip) => (
                <button
                  key={chip.key}
                  type="button"
                  aria-label={chip.label}
                  className="inline-flex min-h-7 max-w-full items-center gap-1 rounded-md border border-border bg-muted px-2 text-xs text-muted-foreground hover:bg-muted/80"
                  onClick={chip.clear}
                >
                  <span className="inline-flex min-w-0 items-center gap-1 truncate">
                    {chip.key === "label" && selectedLabelFacet?.labelDefinition ? (
                      <>
                        <span>{`${t("chat.models.labelFilter")}: `}</span>
                        <ModelLabelInlineContent label={selectedLabelFacet.labelDefinition} />
                      </>
                    ) : chip.content ? (
                      chip.content
                    ) : (
                      chip.label
                    )}
                  </span>
                  <X className="h-3 w-3 shrink-0" />
                </button>
              ))}
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">{t("chat.models.noActiveFilters")}</p>
          )}
        </div>
        <div className="space-y-3 border-t border-border pt-3">
          <p className="text-xs font-medium text-muted-foreground">{t("chat.models.filterByAttributes")}</p>
          <ModelSelectorChoiceGroup
            label={t("chat.models.capabilityFilter")}
            value={currentFilterSortState.capabilityFilter}
            options={capabilityOptions}
            onValueChange={(capabilityFilter) => setFilterSortState({ capabilityFilter })}
            variant="capability"
          />
          <ModelSelectorChoiceGroup
            label={t("chat.models.labelFilter")}
            value={
              currentFilterSortState.labelFilterMode === "specific"
                ? (currentFilterSortState.labelId ?? "all")
                : currentFilterSortState.labelFilterMode
            }
            options={labelOptions}
            onValueChange={(value) => {
              if (value === "all" || value === "any" || value === "none") {
                setFilterSortState({ labelFilterMode: value, labelId: null });
                return;
              }
              const label = modelFacets.labels.find((option) => option.value === value);
              if (label) setFilterSortState({ labelFilterMode: "specific", labelId: trustedModelLabelId(label.value) });
            }}
          />
          <ModelSelectorChoiceGroup
            label={t("chat.models.favoriteFilter")}
            value={currentFilterSortState.favoriteFilter}
            options={favoriteOptions}
            onValueChange={(favoriteFilter) => setFilterSortState({ favoriteFilter })}
          />
        </div>
        <div className="space-y-3 border-t border-border pt-3">
          <p className="text-xs font-medium text-muted-foreground">{t("chat.models.filterBySource")}</p>
          <ModelSelectorChoiceGroup
            label={t("chat.models.providerFilter")}
            value={toProviderChoiceValue(currentFilterSortState.providerId)}
            options={providerOptions}
            onValueChange={(value) => setFilterSortState({ providerId: fromProviderChoiceValue(value) })}
          />
          <ModelSelectorChoiceGroup
            label={t("chat.models.runningFilter")}
            value={currentFilterSortState.runningFilter}
            options={runningOptions}
            onValueChange={setRunningFilter}
          />
          <ModelSizeRangeFilter
            sizeRange={currentFilterSortState.sizeRange}
            includeUnknownSize={currentFilterSortState.includeUnknownSize}
            onSizeRangeChange={(sizeRange) => setFilterSortState({ sizeRange })}
            onIncludeUnknownSizeChange={(includeUnknownSize) => setFilterSortState({ includeUnknownSize })}
            t={t}
          />
        </div>
      </PopoverContent>
    </Popover>
  );
};

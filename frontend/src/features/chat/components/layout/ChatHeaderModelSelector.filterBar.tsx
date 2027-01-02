import { ChevronsDownUp, ChevronsUpDown, Layers, Star } from "lucide-react";
import type { KeyboardEvent, ReactNode, RefObject } from "react";
import { Button } from "@/components/ui/button";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { cn } from "@/lib/utils";
import type { ChatModelGroupingMode } from "@/types/api/types.gen";
import type { TranslationFunction } from "@/types/translation";
import type {
  ModelRunningFilter,
  ModelSelectorFacetOption,
  ModelSelectorFilterSortState,
  ModelSelectorLabelFacetOption,
} from "@/utils/modelSelectorView";
import { ModelFilterPopover } from "./ModelFilterPopover";
import { ModelSortPopover } from "./ModelSortPopover";

interface ChatHeaderModelFilterInputProps {
  modelFilterInputRef: RefObject<HTMLInputElement | null>;
  modelFilter: string;
  setModelFilter: (value: string) => void;
  stopModelFilterKeyPropagation: (event: KeyboardEvent<HTMLInputElement>) => void;
}

interface ChatHeaderModelFilterFavoriteProps {
  isPinMarkedModelsFirstEnabled: boolean;
  setStoredPinMarkedModelsFirst: (value: boolean) => void;
}

interface ChatHeaderModelFilterGroupingProps {
  selectorGroupingMode: ChatModelGroupingMode;
  isSelectorGroupingActive: boolean;
  groupButtonTitle: string;
  groupingModeValueLabel: string;
  interaction: {
    handleGroupLongPressStart: () => void;
    handleGroupLongPressEnd: () => void;
    handleGroupingCycle: () => void;
  };
  collapse: {
    areAllExpanded: boolean;
    isGroupingActive: boolean;
    handleToggleAllCollapse: () => void;
  };
}

interface ChatHeaderModelFilterOptionsProps {
  currentFilterSortState: ModelSelectorFilterSortState;
  modelFacets: {
    providers: ModelSelectorFacetOption[];
    labels: ModelSelectorLabelFacetOption[];
  };
  isFilterActive: boolean;
  isSortActive: boolean;
  setRunningFilter: (value: ModelRunningFilter) => void;
  setFilterSortState: (patch: Partial<Omit<ModelSelectorFilterSortState, "version">>) => void;
}

export interface ChatHeaderModelFilterBarProps {
  modelLibraryLink?: ReactNode;
  input: ChatHeaderModelFilterInputProps;
  favorite: ChatHeaderModelFilterFavoriteProps;
  grouping: ChatHeaderModelFilterGroupingProps;
  options: ChatHeaderModelFilterOptionsProps;
  t: TranslationFunction;
}

export const ChatHeaderModelFilterBar = ({
  modelLibraryLink,
  input: { modelFilterInputRef, ...input },
  favorite,
  grouping,
  options,
  t,
}: ChatHeaderModelFilterBarProps) => (
  <div className="flex min-w-0 flex-col gap-2 md:flex-row md:items-center">
    <div className="min-w-0 flex-1">
      <ClearableSearchInput
        ref={modelFilterInputRef}
        value={input.modelFilter}
        onValueChange={input.setModelFilter}
        placeholder={t("chat.models.filterPlaceholder")}
        onKeyDownCapture={input.stopModelFilterKeyPropagation}
        onKeyUpCapture={input.stopModelFilterKeyPropagation}
        onKeyDown={input.stopModelFilterKeyPropagation}
        onPointerDown={(event) => event.stopPropagation()}
      />
    </div>
    <div
      className="flex flex-wrap items-center gap-1"
      data-testid="model-select-filter-controls"
      onPointerDown={(event) => event.stopPropagation()}
    >
      {modelLibraryLink ? <div data-testid="model-select-library-link-slot">{modelLibraryLink}</div> : null}
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        className={favorite.isPinMarkedModelsFirstEnabled ? "bg-info text-info-foreground hover:bg-info/80" : undefined}
        aria-pressed={favorite.isPinMarkedModelsFirstEnabled}
        aria-label={t("chat.models.pinMarkedFirst")}
        title={t("chat.models.pinMarkedFirst")}
        onPointerDown={(event) => event.stopPropagation()}
        onClick={(event) => {
          event.stopPropagation();
          favorite.setStoredPinMarkedModelsFirst(!favorite.isPinMarkedModelsFirstEnabled);
        }}
      >
        <Star className={favorite.isPinMarkedModelsFirstEnabled ? "h-4 w-4 fill-current" : "h-4 w-4"} />
      </Button>
      <div className="flex items-center gap-1">
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          className={cn(
            "relative",
            grouping.isSelectorGroupingActive && "bg-info text-info-foreground hover:bg-info/80",
          )}
          data-testid="model-select-grouping-toggle"
          aria-label={t("chat.models.grouping")}
          title={grouping.groupButtonTitle}
          onPointerDown={(event) => {
            event.stopPropagation();
            grouping.interaction.handleGroupLongPressStart();
          }}
          onPointerUp={grouping.interaction.handleGroupLongPressEnd}
          onPointerLeave={grouping.interaction.handleGroupLongPressEnd}
          onClick={(event) => {
            event.stopPropagation();
            grouping.interaction.handleGroupingCycle();
          }}
        >
          <Layers className="h-4 w-4" />
          {grouping.isSelectorGroupingActive && (
            <span className="absolute right-0.5 top-0.5 flex h-3 w-3 items-center justify-center rounded-full bg-info-foreground text-[8px] font-bold leading-none text-info">
              {grouping.selectorGroupingMode === "family" ? "F" : "P"}
            </span>
          )}
        </Button>
        <span className="hidden w-16 flex-col leading-tight text-muted-foreground select-none md:flex">
          <span className="truncate text-[10px]">{t("chat.models.groupingByHeading")}</span>
          <span className="truncate text-xs">{grouping.groupingModeValueLabel}</span>
        </span>
      </div>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label={grouping.collapse.areAllExpanded ? t("chat.models.collapseAll") : t("chat.models.expandAll")}
        title={grouping.collapse.areAllExpanded ? t("chat.models.collapseAll") : t("chat.models.expandAll")}
        disabled={!grouping.isSelectorGroupingActive || !grouping.collapse.isGroupingActive}
        onPointerDown={(event) => event.stopPropagation()}
        onClick={(event) => {
          event.stopPropagation();
          grouping.collapse.handleToggleAllCollapse();
        }}
      >
        {grouping.collapse.areAllExpanded ? (
          <ChevronsDownUp className="h-4 w-4" />
        ) : (
          <ChevronsUpDown className="h-4 w-4" />
        )}
      </Button>
      <ModelFilterPopover
        currentFilterSortState={options.currentFilterSortState}
        modelFacets={options.modelFacets}
        isFilterActive={options.isFilterActive}
        setRunningFilter={options.setRunningFilter}
        setFilterSortState={options.setFilterSortState}
        t={t}
      />
      <ModelSortPopover
        currentFilterSortState={options.currentFilterSortState}
        isSortActive={options.isSortActive}
        setFilterSortState={options.setFilterSortState}
        t={t}
      />
    </div>
  </div>
);

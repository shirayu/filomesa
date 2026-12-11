import { ArrowUpDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverCloseButton, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { ModelSelectorFilterSortState, ModelSortMode } from "@/utils/modelSelectorView";

interface ModelSortPopoverProps {
  currentFilterSortState: ModelSelectorFilterSortState;
  isSortActive: boolean;
  setFilterSortState: (patch: Partial<Omit<ModelSelectorFilterSortState, "version">>) => void;
  t: (key: string) => string;
}

interface SortOption {
  value: ModelSortMode;
  labelKey: string;
}

const SORT_OPTIONS: SortOption[] = [
  { value: "default", labelKey: "chat.models.sortDefault" },
  { value: "name", labelKey: "chat.models.sortName" },
  { value: "provider", labelKey: "chat.models.sortProvider" },
  { value: "size_asc", labelKey: "chat.models.sortSizeAsc" },
  { value: "size_desc", labelKey: "chat.models.sortSizeDesc" },
  { value: "context_window_asc", labelKey: "chat.models.sortContextWindowAsc" },
  { value: "context_window_desc", labelKey: "chat.models.sortContextWindowDesc" },
  { value: "running", labelKey: "chat.models.sortRunning" },
  { value: "favorite", labelKey: "chat.models.sortFavorite" },
];

function SortOptionGrid({
  options,
  currentSortMode,
  onSelect,
  t,
}: {
  options: SortOption[];
  currentSortMode: ModelSortMode;
  onSelect: (value: ModelSortMode) => void;
  t: (key: string) => string;
}) {
  return (
    <div className="grid grid-cols-2 gap-1" role="radiogroup" aria-label={t("chat.models.sortMode")}>
      {options.map((option) => {
        const isSelected = currentSortMode === option.value;
        return (
          <label
            key={option.value}
            className={
              isSelected
                ? "inline-flex min-h-8 cursor-pointer items-center rounded-md border border-info bg-info px-2.5 py-1 text-left text-xs font-medium text-info-foreground"
                : "inline-flex min-h-8 cursor-pointer items-center rounded-md border border-border bg-background px-2.5 py-1 text-left text-xs text-foreground hover:bg-muted"
            }
          >
            <input type="radio" className="sr-only" checked={isSelected} onChange={() => onSelect(option.value)} />
            {t(option.labelKey)}
          </label>
        );
      })}
    </div>
  );
}

export const ModelSortPopover = ({
  currentFilterSortState,
  isSortActive,
  setFilterSortState,
  t,
}: ModelSortPopoverProps) => (
  <Popover>
    <PopoverTrigger asChild>
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        className={isSortActive ? "bg-info text-info-foreground hover:bg-info/80" : undefined}
        aria-label={t("chat.models.sortOptions")}
        title={t("chat.models.sortOptions")}
        onPointerDown={(event) => event.stopPropagation()}
        onClick={(event) => event.stopPropagation()}
      >
        <ArrowUpDown className="h-4 w-4" />
      </Button>
    </PopoverTrigger>
    <PopoverContent
      className="w-72 max-w-[calc(100vw-2rem)] space-y-2 p-3"
      data-testid="popover-content"
      onPointerDown={(event) => event.stopPropagation()}
      onClick={(event) => event.stopPropagation()}
    >
      <PopoverCloseButton closeLabel={t("common.actions.close")} />
      <div className="space-y-1.5 pr-6">
        <div className="text-xs font-medium text-muted-foreground">{t("chat.models.sortMode")}</div>
        <SortOptionGrid
          options={SORT_OPTIONS}
          currentSortMode={currentFilterSortState.sortMode}
          onSelect={(value) => setFilterSortState({ sortMode: value })}
          t={t}
        />
      </div>
    </PopoverContent>
  </Popover>
);

import { ArrowRight, Copy, Search, Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import {
  SelectableTableRow,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { ModelAnnotationMergeCandidate } from "@/types/api/types.gen";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import { ModelTableOperationsHeader, ModelTableSelectionActionBar } from "./ModelTableOperations";

export type SavedOnlyBulkSelection = {
  isBulkSelectionMode: boolean;
  selectedSavedOnlyKeys: Set<ModelAnnotationKey>;
  onBulkSelectionModeChange: (enabled: boolean) => void;
  onToggleSavedOnly: (key: ModelAnnotationKey, checked: boolean) => void;
  onToggleSavedOnlySelectAll: (checked: boolean) => void;
};

export type SavedOnlyRowCommands = {
  onCopy: (key: ModelAnnotationKey) => void;
  onDelete: (keys: ModelAnnotationKey[]) => void;
  onReviewSuggestion: (candidate: ModelAnnotationMergeCandidate) => void;
};

export type SavedOnlySearch = {
  savedOnlyFilter: string;
  onSavedOnlyFilterChange: (value: string) => void;
};

export type SavedOnlyRows = {
  savedOnlyItems: ModelCatalogViewItem[];
  totalSavedOnlyCount: number;
  suggestionsBySourceKey: Map<ModelAnnotationKey, ModelAnnotationMergeCandidate[]>;
};

type SavedOnlyAnnotationsSectionProps = {
  rows: SavedOnlyRows;
  search: SavedOnlySearch;
  isLoading: boolean;
  isDeleting: boolean;
  bulkSelection: SavedOnlyBulkSelection;
  rowCommands: SavedOnlyRowCommands;
};

export const SavedOnlyAnnotationsSection = ({
  rows,
  search,
  isLoading,
  isDeleting,
  bulkSelection,
  rowCommands,
}: SavedOnlyAnnotationsSectionProps) => {
  const { savedOnlyItems, totalSavedOnlyCount, suggestionsBySourceKey } = rows;
  const { savedOnlyFilter, onSavedOnlyFilterChange } = search;
  const {
    isBulkSelectionMode,
    selectedSavedOnlyKeys,
    onBulkSelectionModeChange,
    onToggleSavedOnly,
    onToggleSavedOnlySelectAll,
  } = bulkSelection;
  const { onCopy, onDelete, onReviewSuggestion } = rowCommands;
  const { t } = useTranslation();
  const allSelected =
    savedOnlyItems.length > 0 && savedOnlyItems.every((item) => selectedSavedOnlyKeys.has(item.canonicalModelKey));

  return (
    <section className="rounded-md border border-border">
      <ModelTableOperationsHeader
        title={t("models.transfer.savedOnlyTitle")}
        description={t("models.transfer.savedOnlyDescription")}
        resultSummary={t("models.transfer.savedOnlyCount", {
          count: savedOnlyItems.length,
          total: totalSavedOnlyCount,
        })}
        primarySwitch={{
          label: t("models.transfer.bulk.mode"),
          checked: isBulkSelectionMode,
          disabled: isDeleting,
          onCheckedChange: onBulkSelectionModeChange,
        }}
      >
        <div className="relative lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <ClearableSearchInput
            value={savedOnlyFilter}
            onValueChange={onSavedOnlyFilterChange}
            placeholder={t("models.transfer.searchSavedAnnotations")}
            className="pl-9"
          />
        </div>
      </ModelTableOperationsHeader>
      {isBulkSelectionMode ? (
        <ModelTableSelectionActionBar
          modeLabel={t("models.transfer.bulk.mode")}
          selectedCountLabel={t("models.transfer.bulk.selectedCount", { count: selectedSavedOnlyKeys.size })}
        >
          <Button
            type="button"
            variant="secondary"
            disabled={selectedSavedOnlyKeys.size === 0 || isDeleting}
            onClick={() => onDelete(Array.from(selectedSavedOnlyKeys))}
          >
            <Trash2 className="mr-2 h-4 w-4" />
            {t("models.transfer.bulk.delete")}
          </Button>
        </ModelTableSelectionActionBar>
      ) : null}
      <Table responsiveMode="scroll">
        <TableHeader>
          <TableRow>
            {isBulkSelectionMode ? (
              <TableHead className="w-10">
                <Checkbox
                  aria-label={t("models.transfer.selectAllSavedOnly")}
                  checked={allSelected}
                  onCheckedChange={(checked) => onToggleSavedOnlySelectAll(checked === true)}
                />
              </TableHead>
            ) : null}
            <TableHead>{t("models.transfer.table.savedSetting")}</TableHead>
            <TableHead>{t("models.transfer.table.suggestedCopy")}</TableHead>
            <TableHead className="text-right">{t("common.labels.actions")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {savedOnlyItems.map((item) => {
            const suggestions = suggestionsBySourceKey.get(item.canonicalModelKey) ?? [];
            const primarySuggestion = suggestions[0];
            return (
              <SelectableTableRow
                key={item.canonicalModelKey}
                data-testid="virtua-saved-only-row"
                data-model-key={item.canonicalModelKey}
                selectable={isBulkSelectionMode}
                selected={selectedSavedOnlyKeys.has(item.canonicalModelKey)}
                onSelect={() =>
                  onToggleSavedOnly(item.canonicalModelKey, !selectedSavedOnlyKeys.has(item.canonicalModelKey))
                }
              >
                {isBulkSelectionMode ? (
                  <TableCell>
                    <Checkbox
                      aria-label={t("models.transfer.selectSavedOnly", { name: item.displayName })}
                      checked={selectedSavedOnlyKeys.has(item.canonicalModelKey)}
                      onCheckedChange={(checked) => onToggleSavedOnly(item.canonicalModelKey, checked === true)}
                    />
                  </TableCell>
                ) : null}
                <TableCell className="min-w-[240px] break-words">
                  <div className="space-y-1">
                    <div className="truncate text-sm font-medium">{item.displayName}</div>
                    <div className="break-all font-mono text-xs text-muted-foreground">{item.canonicalModelKey}</div>
                  </div>
                </TableCell>
                <TableCell className="min-w-[220px] break-words">
                  {primarySuggestion ? (
                    <div className="flex flex-col gap-2 text-sm">
                      <span className="text-muted-foreground">{primarySuggestion.target_display_name}</span>
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        className="w-fit"
                        onClick={() => onReviewSuggestion(primarySuggestion)}
                      >
                        <ArrowRight className="mr-2 h-4 w-4" />
                        {t("models.transfer.reviewSuggested")}
                      </Button>
                    </div>
                  ) : (
                    <span className="text-sm text-muted-foreground">{t("models.transfer.noRowSuggestion")}</span>
                  )}
                </TableCell>
                <TableCell className="whitespace-nowrap text-right">
                  <div className="flex flex-wrap justify-end gap-2">
                    <Button
                      type="button"
                      size="icon"
                      variant="secondary"
                      aria-label={t("models.transfer.copy")}
                      title={t("models.transfer.copy")}
                      onClick={() => onCopy(item.canonicalModelKey)}
                    >
                      <Copy className="h-4 w-4" />
                    </Button>
                    <DeleteTriggerButton
                      type="button"
                      size="icon"
                      aria-label={t("common.actions.delete")}
                      title={t("common.actions.delete")}
                      onClick={() => onDelete([item.canonicalModelKey])}
                    />
                  </div>
                </TableCell>
              </SelectableTableRow>
            );
          })}
          {savedOnlyItems.length === 0 ? (
            <TableRow>
              <TableCell colSpan={isBulkSelectionMode ? 4 : 3} className="py-10 text-center text-muted-foreground">
                {isLoading ? t("common.states.loading") : t("models.transfer.noSavedOnly")}
              </TableCell>
            </TableRow>
          ) : null}
        </TableBody>
      </Table>
    </section>
  );
};

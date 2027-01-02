import { Loader2, RefreshCw, Tags } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { ModelLabelInlineContent } from "@/components/ModelLabelDisplay";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import type { ModelLabelDefinition, ModelLabelGroupDefinition, ModelSettingUpdate } from "@/types/api/types.gen";
import {
  type ModelAnnotationKey,
  type ModelLabelGroupId,
  type ModelLabelId,
  parseModelLabelId,
} from "@/types/semantic-types.gen";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import { ModelLibraryCompactCard } from "./ModelLibraryCompactCard";
import { ModelLibraryTableRow } from "./ModelLibraryTableRow";
import { ModelTableOperationsHeader, ModelTableSelectionActionBar } from "./ModelTableOperations";

export type ModelLibraryTableBulkSelection = {
  isBulkSelectionMode: boolean;
  selectedItemsCount: number;
  selectedKeys: Set<ModelAnnotationKey>;
  bulkLabelId: ModelLabelId | null;
  isSaving: boolean;
  onBulkLabelChange: (labelId: ModelLabelId) => void;
  onApplyBulkLabel: (mode: "add" | "remove") => void;
  onBulkSelectionModeStart: () => void;
  onBulkSelectionModeCancel: () => void;
  onToggleSelected: (key: ModelAnnotationKey, checked: boolean) => void;
  onToggleSelectAll: (checked: boolean) => void;
};

export type ModelLibraryTableAnnotation = {
  annotationOpenKey: ModelAnnotationKey | null;
  onAnnotationOpenChange: (key: ModelAnnotationKey, open: boolean) => void;
  onSaveAnnotation: (key: ModelAnnotationKey, preference: ModelSettingUpdate) => Promise<void> | void;
};

export type ModelLibraryTableLabelCatalog = {
  labels: ModelLabelDefinition[];
  labelGroups: ModelLabelGroupDefinition[];
};

export type ModelLibraryCatalog = {
  items: ModelCatalogViewItem[];
  labelCatalog: ModelLibraryTableLabelCatalog;
  totalCount: number;
};

type ModelLibraryTableProps = {
  catalog: ModelLibraryCatalog;
  headerControls: ReactNode;
  isLoading: boolean;
  onRefresh: () => void;
  bulkSelection: ModelLibraryTableBulkSelection;
  annotation: ModelLibraryTableAnnotation;
};

export const ModelLibraryTable = ({
  catalog,
  isLoading,
  onRefresh,
  headerControls,
  bulkSelection,
  annotation,
}: ModelLibraryTableProps) => {
  const { items, labelCatalog, totalCount } = catalog;
  const { labels, labelGroups } = labelCatalog;
  const { t } = useTranslation();
  const {
    isBulkSelectionMode,
    selectedItemsCount,
    bulkLabelId,
    isSaving,
    onBulkLabelChange,
    onApplyBulkLabel,
    onBulkSelectionModeStart,
    onBulkSelectionModeCancel,
  } = bulkSelection;
  const labelGroupsById = new Map(labelGroups.map((group) => [group.group_id, group]));
  const isWideLayout = useMediaQuery(MEDIA_QUERIES.lg, { defaultValue: true });
  // lint: closed-contract-boundary-exempt - Radix Select value prop is a third-party string-typed API
  const bulkLabelSelectValue: string = bulkLabelId ?? "";

  return (
    <section>
      <ModelTableOperationsHeader
        title={t("models.library.modelsTitle")}
        description={t("models.library.modelsDescription")}
        resultSummary={t("models.library.modelsCount", { count: items.length, total: totalCount })}
        primaryAction={{
          label: t("common.actions.refresh"),
          icon: <RefreshCw className={`mr-2 h-4 w-4 ${isLoading ? "animate-spin" : ""}`} />,
          disabled: isLoading,
          onClick: onRefresh,
        }}
        primarySwitch={{
          label: t("models.library.bulk.mode"),
          checked: isBulkSelectionMode,
          disabled: isSaving,
          onCheckedChange: (checked) => (checked ? onBulkSelectionModeStart() : onBulkSelectionModeCancel()),
        }}
      >
        {headerControls}
      </ModelTableOperationsHeader>
      {isBulkSelectionMode ? (
        <ModelTableSelectionActionBar
          modeLabel={t("models.library.bulk.mode")}
          selectedCountLabel={t("models.library.bulk.selectedCount", { count: selectedItemsCount })}
        >
          <Select value={bulkLabelSelectValue} onValueChange={(value) => onBulkLabelChange(parseModelLabelId(value))}>
            <SelectTrigger>
              <SelectValue placeholder={t("models.library.bulk.selectLabel")} />
            </SelectTrigger>
            <SelectContent>
              {labels.map((label) => {
                // lint: closed-contract-boundary-exempt - Radix SelectItem value prop is a third-party string-typed API
                const optionValue: string = label.label_id;
                return (
                  <SelectItem key={label.label_id} value={optionValue}>
                    <span className="inline-flex items-center gap-1">
                      <ModelLabelInlineContent label={label} />
                    </span>
                  </SelectItem>
                );
              })}
            </SelectContent>
          </Select>
          <Button
            type="button"
            variant="secondary"
            disabled={!bulkLabelId || selectedItemsCount === 0 || isSaving}
            onClick={() => onApplyBulkLabel("add")}
          >
            <Tags className="mr-2 h-4 w-4" />
            {t("models.library.bulk.add")}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!bulkLabelId || selectedItemsCount === 0 || isSaving}
            onClick={() => onApplyBulkLabel("remove")}
          >
            {t("models.library.bulk.remove")}
          </Button>
        </ModelTableSelectionActionBar>
      ) : null}
      {isLoading ? (
        <div className="flex items-center justify-center gap-2 py-12 text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" />
          {t("common.states.loading")}
        </div>
      ) : isWideLayout ? (
        <ModelLibraryAdaptiveTable
          items={items}
          labelDefinitions={labels}
          labelGroupsById={labelGroupsById}
          bulkSelection={bulkSelection}
          annotation={annotation}
        />
      ) : (
        <ModelLibraryCompactList
          items={items}
          labelDefinitions={labels}
          labelGroupsById={labelGroupsById}
          bulkSelection={bulkSelection}
          annotation={annotation}
        />
      )}
    </section>
  );
};

type ModelLibraryViewProps = {
  items: ModelCatalogViewItem[];
  labelDefinitions: ModelLabelDefinition[];
  labelGroupsById: Map<ModelLabelGroupId, ModelLabelGroupDefinition>;
  bulkSelection: ModelLibraryTableBulkSelection;
  annotation: ModelLibraryTableAnnotation;
};

const ModelLibraryAdaptiveTable = ({
  items,
  labelDefinitions,
  labelGroupsById,
  bulkSelection,
  annotation,
}: ModelLibraryViewProps) => {
  const { t } = useTranslation();
  const { isBulkSelectionMode, selectedKeys, onToggleSelected, onToggleSelectAll } = bulkSelection;
  const allSelected = items.length > 0 && items.every((item) => selectedKeys.has(item.canonicalModelKey));

  return (
    <Table responsiveMode="adaptive">
      <TableHeader>
        <TableRow>
          {isBulkSelectionMode ? (
            <TableHead className="w-[4%] px-2">
              <Checkbox
                checked={allSelected}
                onCheckedChange={(checked) => onToggleSelectAll(checked === true)}
                aria-label={t("models.library.table.selectAll")}
              />
            </TableHead>
          ) : null}
          <TableHead className={`${isBulkSelectionMode ? "w-[20%]" : "w-[24%]"} whitespace-normal px-2`}>
            {t("models.library.table.model")}
          </TableHead>
          <TableHead className="w-[10%] whitespace-normal px-2">{t("models.library.table.labels")}</TableHead>
          <TableHead className="w-[11%] whitespace-normal px-2">{t("models.library.table.providers")}</TableHead>
          <TableHead className="w-[11%] whitespace-normal px-2">{t("models.library.table.size")}</TableHead>
          <TableHead className="w-[8%] whitespace-normal px-2">{t("models.library.table.contextWindow")}</TableHead>
          <TableHead className="w-[10%] whitespace-normal px-2">{t("models.library.table.capabilities")}</TableHead>
          <TableHead className="w-[7%] whitespace-normal px-2">{t("models.library.table.family")}</TableHead>
          <TableHead className="w-[12%] whitespace-normal px-2">{t("models.library.table.annotation")}</TableHead>
          <TableHead className="w-[7%] px-2 text-right">{t("common.labels.actions")}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {items.map((item) => (
          <ModelLibraryTableRow
            key={item.canonicalModelKey}
            item={item}
            isBulkSelectionMode={isBulkSelectionMode}
            isSelected={selectedKeys.has(item.canonicalModelKey)}
            labelDefinitions={labelDefinitions}
            labelGroupsById={labelGroupsById}
            onToggleSelected={onToggleSelected}
            annotation={{
              annotationOpen: annotation.annotationOpenKey === item.canonicalModelKey,
              onAnnotationOpenChange: annotation.onAnnotationOpenChange,
              onSaveAnnotation: annotation.onSaveAnnotation,
            }}
          />
        ))}
        {items.length === 0 ? (
          <TableRow>
            <TableCell colSpan={isBulkSelectionMode ? 10 : 9} className="py-10 text-center text-muted-foreground">
              {t("models.library.empty")}
            </TableCell>
          </TableRow>
        ) : null}
      </TableBody>
    </Table>
  );
};

const ModelLibraryCompactList = ({
  items,
  labelDefinitions,
  labelGroupsById,
  bulkSelection,
  annotation,
}: ModelLibraryViewProps) => {
  const { t } = useTranslation();
  const { isBulkSelectionMode, selectedKeys, onToggleSelected } = bulkSelection;

  return (
    <div>
      {items.map((item) => (
        <ModelLibraryCompactCard
          key={item.canonicalModelKey}
          item={item}
          labelDefinitions={labelDefinitions}
          labelGroupsById={labelGroupsById}
          isBulkSelectionMode={isBulkSelectionMode}
          isSelected={selectedKeys.has(item.canonicalModelKey)}
          onToggleSelected={onToggleSelected}
          annotation={{
            annotationOpen: annotation.annotationOpenKey === item.canonicalModelKey,
            onAnnotationOpenChange: annotation.onAnnotationOpenChange,
            onSaveAnnotation: annotation.onSaveAnnotation,
          }}
        />
      ))}
      {items.length === 0 ? (
        <p className="py-10 text-center text-sm text-muted-foreground">{t("models.library.empty")}</p>
      ) : null}
    </div>
  );
};

import { Edit3, GitMerge } from "lucide-react";
import { useTranslation } from "react-i18next";
import {
  ModelLabelBadge,
  ModelLabelInlineContent,
  modelLabelGroupAccentStyle,
  modelLabelGroupRowStyle,
} from "@/components/ModelLabelDisplay";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { ModelLabelDefinition, ModelLabelGroupDefinition } from "@/types/api/types.gen";
import { type ModelLabelId, parseModelLabelId } from "@/types/semantic-types.gen";
import { compareModelLabels } from "@/utils/modelLabels";
import { LabelCreateControls, type LabelCreateDraft } from "./ModelLibraryLabelCreateControls";
import { ModelTableOperationsHeader } from "./ModelTableOperations";
import { GROUP_SENTINELS } from "./modelLibrarySentinels";
import type { PendingLabelAction } from "./modelLibraryTypes";

function sortLabelsByGroup(
  labels: ModelLabelDefinition[],
  groups: ModelLabelGroupDefinition[],
): ModelLabelDefinition[] {
  const groupOrder = new Map(groups.map((group, index) => [group.group_id, index]));
  return [...labels].sort((left, right) => {
    const leftRank = left.group_id ? (groupOrder.get(left.group_id) ?? groups.length) : groups.length;
    const rightRank = right.group_id ? (groupOrder.get(right.group_id) ?? groups.length) : groups.length;
    if (leftRank !== rightRank) return leftRank - rightRank;
    return compareModelLabels(left, right);
  });
}

const parseOptionalLabelId = (value: string): ModelLabelId | null => (value ? parseModelLabelId(value) : null);

export type LabelMergeWorkflow = {
  mergeSourceId: ModelLabelId | null;
  mergeTargetId: ModelLabelId | null;
  onMergeSourceChange: (value: ModelLabelId | null) => void;
  onMergeTargetChange: (value: ModelLabelId | null) => void;
};

export type LabelCatalog = {
  labels: ModelLabelDefinition[];
  groups: ModelLabelGroupDefinition[];
  labelUsage: Map<ModelLabelId, number>;
};

type LabelManagerProps = {
  catalog: LabelCatalog;
  isSaving: boolean;
  onCreateLabel: () => void;
  onEditLabel: (label: ModelLabelDefinition) => void;
  onPendingActionChange: (action: PendingLabelAction) => void;
  createDraft: LabelCreateDraft;
  merge: LabelMergeWorkflow;
};

export const ModelLibraryLabelManager = ({
  catalog,
  isSaving,
  onCreateLabel,
  onEditLabel,
  onPendingActionChange,
  createDraft,
  merge,
}: LabelManagerProps) => {
  const { labels, groups, labelUsage } = catalog;
  const { mergeSourceId, mergeTargetId, onMergeSourceChange, onMergeTargetChange } = merge;
  const { t } = useTranslation();
  const groupsById = new Map(groups.map((group) => [group.group_id, group]));
  const sortedLabels = sortLabelsByGroup(labels, groups);
  // lint: closed-contract-boundary-exempt - Radix Select value prop is a third-party string-typed API
  const mergeSourceSelectValue: string = mergeSourceId ?? "";
  // lint: closed-contract-boundary-exempt - Radix Select value prop is a third-party string-typed API
  const mergeTargetSelectValue: string = mergeTargetId ?? "";

  return (
    <section>
      <ModelTableOperationsHeader
        title={t("models.library.labels.title")}
        description={t("models.library.labels.description")}
        resultSummary={t("models.library.labels.count", { count: labels.length })}
        controlsClassName="md:grid-cols-[minmax(120px,max-content)_minmax(180px,1fr)_minmax(180px,220px)_auto]"
      >
        <LabelCreateControls groups={groups} isSaving={isSaving} onCreateLabel={onCreateLabel} draft={createDraft} />
      </ModelTableOperationsHeader>

      <div className="border-b border-border p-4">
        <div className="grid gap-2 md:grid-cols-[1fr_1fr_auto]">
          <Select
            value={mergeSourceSelectValue}
            onValueChange={(value) => onMergeSourceChange(parseOptionalLabelId(value))}
          >
            <SelectTrigger>
              <SelectValue placeholder={t("models.library.labels.mergeSource")} />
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
          <Select
            value={mergeTargetSelectValue}
            onValueChange={(value) => onMergeTargetChange(parseOptionalLabelId(value))}
          >
            <SelectTrigger>
              <SelectValue placeholder={t("models.library.labels.mergeTarget")} />
            </SelectTrigger>
            <SelectContent>
              {labels
                .filter((label) => label.label_id !== mergeSourceId)
                .map((label) => {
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
            disabled={!mergeSourceId || !mergeTargetId || mergeSourceId === mergeTargetId || isSaving}
            onClick={() => {
              if (mergeSourceId && mergeTargetId) {
                onPendingActionChange({ kind: "merge", source: mergeSourceId, target: mergeTargetId });
              }
            }}
          >
            <GitMerge className="mr-2 h-4 w-4" />
            {t("models.library.labels.merge")}
          </Button>
        </div>
      </div>

      <Table responsiveMode="adaptive">
        <TableHeader>
          <TableRow>
            <TableHead className="w-[48%] sm:w-[36%] xl:w-[22%]">{t("models.library.labels.table.label")}</TableHead>
            <TableHead className="hidden w-[20%] sm:table-cell xl:w-[16%]">
              {t("models.library.labels.table.group")}
            </TableHead>
            <TableHead className="w-[22%] sm:w-[18%] xl:w-[14%]">{t("models.library.labels.table.models")}</TableHead>
            <TableHead className="hidden xl:table-cell xl:w-[34%]">
              {t("models.library.labels.table.description")}
            </TableHead>
            <TableHead className="w-[30%] text-right sm:w-[26%] xl:w-[14%]">{t("common.labels.actions")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {sortedLabels.map((label, index) => {
            const group = label.group_id ? groupsById.get(label.group_id) : undefined;
            const groupKey = label.group_id ?? GROUP_SENTINELS.ungroupedRowKey;
            const previousGroupKey =
              index > 0 ? (sortedLabels[index - 1].group_id ?? GROUP_SENTINELS.ungroupedRowKey) : null;
            const isGroupBoundary = previousGroupKey !== null && previousGroupKey !== groupKey;
            return (
              <TableRow
                key={label.label_id}
                style={modelLabelGroupRowStyle(group)}
                className={isGroupBoundary ? "border-t-2 border-t-border" : undefined}
              >
                <TableCell className="align-top">
                  <div className="space-y-1">
                    <ModelLabelBadge label={label} group={group} />
                    <div className="text-xs text-muted-foreground sm:hidden">
                      {group?.name ?? t("models.library.labels.unassignedGroup")}
                    </div>
                    <p className="line-clamp-3 text-xs text-muted-foreground xl:hidden">
                      {label.description || t("models.library.labels.noDescription")}
                    </p>
                  </div>
                </TableCell>
                <TableCell className="hidden align-top sm:table-cell">
                  <Badge variant="outline" style={modelLabelGroupAccentStyle(group)}>
                    {group?.name ?? t("models.library.labels.unassignedGroup")}
                  </Badge>
                </TableCell>
                <TableCell className="align-top text-xs sm:text-sm">
                  {t("models.library.labels.usage", { count: labelUsage.get(label.label_id) ?? 0 })}
                </TableCell>
                <TableCell className="hidden max-w-[320px] break-words text-sm text-muted-foreground xl:table-cell">
                  {label.description || t("models.library.labels.noDescription")}
                </TableCell>
                <TableCell className="align-top">
                  <div className="flex flex-wrap justify-end gap-2">
                    <SurfaceIconButton
                      type="button"
                      size="icon"
                      aria-label={t("common.actions.edit")}
                      title={t("common.actions.edit")}
                      onClick={() => onEditLabel(label)}
                      disabled={isSaving}
                    >
                      <Edit3 className="h-4 w-4" />
                    </SurfaceIconButton>
                    <DeleteTriggerButton
                      type="button"
                      size="icon"
                      aria-label={t("common.actions.delete")}
                      title={t("common.actions.delete")}
                      onClick={() => onPendingActionChange({ kind: "delete", label })}
                      disabled={isSaving}
                    />
                  </div>
                </TableCell>
              </TableRow>
            );
          })}
          {labels.length === 0 ? (
            <TableRow>
              <TableCell colSpan={5} className="py-10 text-center text-muted-foreground">
                {t("models.library.labels.empty")}
              </TableCell>
            </TableRow>
          ) : null}
        </TableBody>
      </Table>
    </section>
  );
};

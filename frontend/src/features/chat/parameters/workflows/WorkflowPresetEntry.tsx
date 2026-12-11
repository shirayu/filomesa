import type { TFunction } from "i18next";
import { ArrowUp, Check, FileText } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import type { WorkflowPresetSummary } from "@/types/api/types.gen";
import type { WorkflowId, WorkflowPresetId } from "@/types/semantic-types.gen";
import { highlightText } from "@/utils/highlight";

type WorkflowPresetEntryData = {
  preset: WorkflowPresetSummary;
  installations: readonly WorkflowDefinition[];
  canManage: boolean;
  importingId: WorkflowPresetId | null;
  updatingWorkflowId: WorkflowId | null;
  searchQuery: string;
};

type WorkflowPresetEntryActions = {
  onImport: (presetId: WorkflowPresetId) => void;
  onUpdatePreset: (workflow: WorkflowDefinition, preset: WorkflowPresetSummary) => void;
};

type WorkflowPresetEntryProps = {
  entry: WorkflowPresetEntryData;
  actions: WorkflowPresetEntryActions;
};

const getPresetStatusLabel = (isUpdating: boolean, outdatedCount: number, t: TFunction): string => {
  if (isUpdating) return t("chat.parameters.workflows.presets.updating");
  if (outdatedCount === 0) return t("chat.parameters.workflows.presets.latest");
  if (outdatedCount === 1) return t("chat.parameters.workflows.presets.updateAvailable");
  return t("chat.parameters.workflows.presets.updatesAvailableButton", { count: outdatedCount });
};

const formatVersionBadge = (version: string): string =>
  version.toLowerCase().startsWith("v") ? version : `v${version}`;

type WorkflowPresetEntryActionData = {
  preset: WorkflowPresetSummary;
  importingId: WorkflowPresetId | null;
  canManage: boolean;
  isInstalled: boolean;
  outdatedCount: number;
  isUpdating: boolean;
};

type WorkflowPresetEntryActionProps = {
  data: WorkflowPresetEntryActionData;
  t: TFunction;
  onImport: (presetId: WorkflowPresetId) => void;
};

const WorkflowPresetAddAction = ({ data, t, onImport }: WorkflowPresetEntryActionProps) => (
  <div className="flex shrink-0 items-center">
    <Button
      type="button"
      size="sm"
      variant="outline"
      className="h-9 w-32 border-primary/50 bg-primary/5 text-xs text-primary hover:bg-primary/10"
      disabled={!data.canManage || data.importingId === data.preset.preset_id}
      onClick={() => onImport(data.preset.preset_id)}
    >
      {data.importingId === data.preset.preset_id
        ? t("chat.parameters.workflows.presets.importing")
        : t("chat.parameters.workflows.presets.importButton")}
    </Button>
  </div>
);

const WorkflowPresetEntryAction = ({ data, t, onImport }: WorkflowPresetEntryActionProps) => {
  if (!data.isInstalled) return <WorkflowPresetAddAction data={data} t={t} onImport={onImport} />;
  return (
    <span
      className={
        data.outdatedCount > 0
          ? "inline-flex h-9 w-32 shrink-0 items-center justify-center gap-1 whitespace-nowrap rounded-md border border-amber-300 bg-amber-50 px-1.5 text-xs font-medium text-amber-900 dark:border-amber-900 dark:bg-amber-950 dark:text-amber-100"
          : "inline-flex h-9 w-32 shrink-0 items-center justify-center gap-1 whitespace-nowrap rounded-md border border-emerald-300 bg-emerald-50 px-1.5 text-xs font-medium text-emerald-900 dark:border-emerald-900 dark:bg-emerald-950 dark:text-emerald-100"
      }
    >
      {data.outdatedCount > 0 ? <ArrowUp className="size-3.5" /> : <Check className="size-3.5" />}
      {getPresetStatusLabel(data.isUpdating, data.outdatedCount, t)}
    </span>
  );
};

export const WorkflowPresetEntry = ({ entry, actions }: WorkflowPresetEntryProps) => {
  const { preset, installations, canManage, importingId, updatingWorkflowId, searchQuery } = entry;
  const { t } = useTranslation();
  const outdatedWorkflows = installations.filter((workflow) => workflow.preset_origin?.version !== preset.version);
  const outdatedCount = outdatedWorkflows.length;
  const isUpdating = installations.some((workflow) => updatingWorkflowId === workflow.id);

  return (
    <article className="min-w-0 border-b border-border/70 py-3 last:border-b-0">
      <div className="flex min-w-0 items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <h4 className="min-w-0 truncate text-base font-semibold leading-tight text-foreground">
            {highlightText(preset.name, searchQuery)}
          </h4>
          {preset.description ? (
            <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted-foreground">
              {highlightText(preset.description, searchQuery)}
            </p>
          ) : null}
          {outdatedCount > 0 && preset.update_note ? (
            <p className="mt-2 flex min-w-0 items-center gap-1 text-xs leading-relaxed text-muted-foreground">
              <FileText className="size-3 shrink-0" aria-hidden="true" />
              <span className="line-clamp-2">{highlightText(preset.update_note, searchQuery)}</span>
            </p>
          ) : null}
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1.5">
          <WorkflowPresetEntryAction
            data={{
              preset,
              importingId,
              canManage,
              isInstalled: installations.length > 0,
              outdatedCount,
              isUpdating,
            }}
            t={t}
            onImport={actions.onImport}
          />
          <Badge variant="secondary" className="h-5 shrink-0 px-1.5 text-[10px] font-medium">
            {formatVersionBadge(preset.version)}
          </Badge>
        </div>
      </div>
      {outdatedWorkflows.length > 0 ? (
        <div className="mt-2 space-y-1.5">
          {outdatedWorkflows.map((workflow) => {
            const installedVersion = workflow.preset_origin?.version;
            return (
              <div
                key={workflow.id}
                className="flex min-w-0 items-center gap-2 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1.5 dark:border-amber-900 dark:bg-amber-950"
              >
                <p className="min-w-0 flex-1 truncate text-xs font-medium text-foreground">{workflow.name}</p>
                {installedVersion ? (
                  <Badge variant="outline" className="h-5 shrink-0 px-1.5 text-[10px] text-muted-foreground">
                    {formatVersionBadge(installedVersion)}
                  </Badge>
                ) : null}
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="w-20 shrink-0 border-amber-300 bg-background text-xs hover:bg-amber-100 dark:border-amber-800 dark:hover:bg-amber-900"
                  disabled={!canManage || updatingWorkflowId === workflow.id}
                  onClick={() => actions.onUpdatePreset(workflow, preset)}
                  aria-label={t("chat.parameters.workflows.presets.updateWorkflow", { name: workflow.name })}
                >
                  {updatingWorkflowId === workflow.id
                    ? t("chat.parameters.workflows.presets.updating")
                    : t("chat.parameters.workflows.presets.updateButton")}
                </Button>
              </div>
            );
          })}
        </div>
      ) : null}
    </article>
  );
};

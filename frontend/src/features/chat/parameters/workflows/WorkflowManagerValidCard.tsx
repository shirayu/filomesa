import { ArrowUpNarrowWide, ChevronDown, Pencil } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { Switch } from "@/components/ui/switch";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import type { WorkflowPresetSummary } from "@/types/api/types.gen";
import type { WorkflowId } from "@/types/semantic-types.gen";
import { WORKFLOW_DEFAULTS } from "@/types/workflow/contracts.gen";
import { toWorkflowMini62IdForDisplay } from "@/utils/workflowMini62Id";
import type { WorkflowDefinition } from "../../automation/types";

type WorkflowManagerValidCardData = {
  workflow: WorkflowDefinition;
  presetUpdate: {
    preset: WorkflowPresetSummary | null;
    isUpdating: boolean;
    onUpdate: (workflow: WorkflowDefinition, preset: WorkflowPresetSummary) => void;
  };
};

type WorkflowManagerValidCardState = {
  isEditable: boolean;
};

type WorkflowEventKey = string;

type WorkflowManagerValidCardActions = {
  onToggleEnabled: (workflowId: WorkflowId, enabled: boolean) => void;
  onToggleEventEnabled: (workflowId: WorkflowId, workflowEventKey: WorkflowEventKey, enabled: boolean) => void;
  onEdit: (workflow: WorkflowDefinition) => void;
  onDelete: (workflow: WorkflowDefinition) => void;
};

type WorkflowManagerValidCardProps = WorkflowManagerValidCardData &
  WorkflowManagerValidCardState &
  WorkflowManagerValidCardActions;

const WorkflowPresetStatus = ({
  workflow,
  preset,
  isEditable,
  isUpdating,
  onUpdate,
}: {
  workflow: WorkflowDefinition;
  preset: WorkflowPresetSummary | null;
  isEditable: boolean;
  isUpdating: boolean;
  onUpdate: (workflow: WorkflowDefinition, preset: WorkflowPresetSummary) => void;
}) => {
  const { t } = useTranslation();
  if (!workflow.preset_origin || !preset) return null;
  const isCurrent = workflow.preset_origin.version === preset.version;
  return (
    <div className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
      <span>
        {isCurrent
          ? t("chat.parameters.workflows.presets.latestVersion", { version: preset.version })
          : t("chat.parameters.workflows.presets.outdatedVersion", {
              installed: workflow.preset_origin.version,
              current: preset.version,
            })}
      </span>
      {!isCurrent && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={!isEditable || isUpdating}
          onClick={() => onUpdate(workflow, preset)}
          aria-label={t("chat.parameters.workflows.presets.updateWorkflow", { name: workflow.name })}
        >
          {isUpdating
            ? t("chat.parameters.workflows.presets.updating")
            : t("chat.parameters.workflows.presets.updateButton")}
        </Button>
      )}
    </div>
  );
};

export const WorkflowManagerValidCard = ({
  workflow,
  presetUpdate,
  isEditable,
  onToggleEnabled,
  onToggleEventEnabled,
  onEdit,
  onDelete,
}: WorkflowManagerValidCardProps) => {
  const { t } = useTranslation();
  const [detailsOpen, setDetailsOpen] = useState(false);
  const isFinePointer = useMediaQuery("(pointer: fine)");
  const showHoverPreview = isFinePointer && !detailsOpen;
  const priority = workflow.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
  const eventBadges = workflow.events
    .map((event) => ({ id: event.id, trigger: event.trigger, enabled: event.enabled !== false }))
    .sort((a, b) => a.trigger.localeCompare(b.trigger));
  const workflowIdForDisplay = toWorkflowMini62IdForDisplay(workflow.id);

  return (
    <div className="group relative z-0 min-w-0 rounded-xl border border-border/70 bg-card/40 transition-[z-index] duration-150 hover:z-20 focus-within:z-20">
      <div
        className={`flex items-start justify-between gap-2 border-b border-border px-3 py-2.5 ${
          workflow.enabled ? "border-transparent bg-emerald-500/15" : "border-border/60 bg-muted/70"
        }`}
      >
        <div className="min-w-0">
          <p className="truncate text-base font-semibold leading-tight">{workflow.name}</p>
          {workflow.description ? (
            <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted-foreground">{workflow.description}</p>
          ) : null}
          <WorkflowPresetStatus
            workflow={workflow}
            preset={presetUpdate.preset}
            isEditable={isEditable}
            isUpdating={presetUpdate.isUpdating}
            onUpdate={presetUpdate.onUpdate}
          />
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <SurfaceIconButton
            type="button"
            size="icon"
            className="touch-target size-11 md:size-9"
            onClick={() => setDetailsOpen((open) => !open)}
            aria-expanded={detailsOpen}
            aria-controls={`workflow-details-${workflowIdForDisplay}`}
            aria-label={
              detailsOpen ? t("chat.parameters.workflows.hideDetails") : t("chat.parameters.workflows.showDetails")
            }
          >
            <ChevronDown className={`h-4 w-4 transition-transform ${detailsOpen ? "rotate-180" : ""}`} />
          </SurfaceIconButton>
          <Switch
            checked={workflow.enabled}
            onCheckedChange={(enabled) => onToggleEnabled(workflow.id, enabled)}
            disabled={!isEditable}
            aria-label={t("chat.parameters.workflows.toggleEnabled")}
          />
        </div>
      </div>
      {(detailsOpen || showHoverPreview) && (
        <div
          id={`workflow-details-${workflowIdForDisplay}`}
          className={
            showHoverPreview
              ? "hidden min-w-0 border-t border-border/70 bg-muted/20 px-3 py-3 group-hover:block group-focus-within:block"
              : "min-w-0 border-t border-border/70 bg-muted/20 px-3 py-3"
          }
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant="secondary" className="h-6 max-w-full gap-1 border-0 px-2 text-[11px] font-medium">
              <span className="font-mono break-all">{workflowIdForDisplay}</span>
            </Badge>
          </div>
          {eventBadges.length > 1 && (
            <div className="mt-2 flex flex-col gap-1">
              {eventBadges.map((badge) => (
                <div key={badge.id} className="flex items-center gap-2">
                  <Switch
                    checked={badge.enabled}
                    onCheckedChange={(enabled) => onToggleEventEnabled(workflow.id, badge.id, enabled)}
                    disabled={!isEditable}
                    aria-label={t("chat.parameters.workflows.toggleEventEnabled")}
                    className="touch-target"
                  />
                  <span
                    className={`font-mono text-[11px] ${badge.enabled ? "" : "text-muted-foreground/50 line-through"}`}
                  >
                    {badge.id}
                  </span>
                  <span
                    className={`text-[11px] ${badge.enabled ? "text-muted-foreground" : "text-muted-foreground/50 line-through"}`}
                  >
                    {" "}
                    ({badge.trigger})
                  </span>
                </div>
              ))}
            </div>
          )}
          <div className="mt-3 flex items-center justify-between gap-1.5">
            <div className="inline-flex items-center gap-1 text-xs text-muted-foreground">
              <ArrowUpNarrowWide className="h-3 w-3" />
              <span>{priority}</span>
            </div>
            <div className="flex items-center gap-1.5">
              <SurfaceIconButton
                type="button"
                size="icon"
                className="touch-target size-11 md:size-9"
                onClick={() => onEdit(workflow)}
                disabled={!isEditable}
                aria-label={t("chat.parameters.workflows.edit")}
              >
                <Pencil className="h-3 w-3" />
              </SurfaceIconButton>
              <DeleteTriggerButton
                type="button"
                size="icon"
                className="touch-target size-11 md:size-9"
                iconClassName="h-3 w-3"
                onClick={() => onDelete(workflow)}
                disabled={!isEditable}
                aria-label={t("chat.parameters.workflows.dialog.delete")}
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

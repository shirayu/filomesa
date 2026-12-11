import { AlertTriangle, ChevronDown, Pencil } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { toWorkflowMini62IdForDisplay } from "@/utils/workflowMini62Id";
import type { InvalidWorkflowRecord } from "../../automation/usecases";

interface WorkflowManagerInvalidCardProps {
  workflow: InvalidWorkflowRecord;
  isEditable: boolean;
  invalidLabel: string;
  editLabel: string;
  deleteLabel: string;
  onEdit: (workflow: InvalidWorkflowRecord) => void;
  onDelete: (workflow: InvalidWorkflowRecord) => void;
}

export const WorkflowManagerInvalidCard = ({
  workflow,
  isEditable,
  invalidLabel,
  editLabel,
  deleteLabel,
  onEdit,
  onDelete,
}: WorkflowManagerInvalidCardProps) => {
  const { t } = useTranslation();
  const [detailsOpen, setDetailsOpen] = useState(false);
  const isFinePointer = useMediaQuery("(pointer: fine)");
  const showHoverPreview = isFinePointer && !detailsOpen;
  const workflowIdForDisplay = toWorkflowMini62IdForDisplay(workflow.id);

  return (
    <div className="group relative z-0 min-w-0 rounded-xl border border-destructive/50 bg-destructive/10 transition-[z-index] duration-150 hover:z-20 focus-within:z-20">
      <div className="flex items-start justify-between gap-2 border-b border-destructive/30 bg-destructive/10 px-3 py-2.5">
        <div className="min-w-0">
          <p className="truncate text-base font-semibold leading-tight">{workflowIdForDisplay}</p>
          <p className="mt-1 whitespace-pre-wrap break-words text-xs leading-relaxed text-destructive/90">
            {workflow.reason}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-1">
          <Badge variant="destructive" className="hidden sm:inline-flex">
            {invalidLabel}
          </Badge>
          <SurfaceIconButton
            type="button"
            size="icon"
            className="touch-target size-11 md:size-9"
            disabled
            aria-label={invalidLabel}
          >
            <AlertTriangle className="h-4 w-4 text-destructive" />
          </SurfaceIconButton>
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
        </div>
      </div>
      {(detailsOpen || showHoverPreview) && (
        <div
          id={`workflow-details-${workflowIdForDisplay}`}
          className={
            showHoverPreview
              ? "hidden min-w-0 border-t border-destructive/40 bg-background/30 px-3 py-3 group-hover:block group-focus-within:block"
              : "min-w-0 border-t border-destructive/40 bg-background/30 px-3 py-3"
          }
        >
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge variant="secondary" className="h-6 max-w-full gap-1 border-0 px-2 text-[11px] font-medium">
              <span className="font-mono break-all">{workflowIdForDisplay}</span>
            </Badge>
            <Badge variant="secondary" className="h-6 max-w-full gap-1 border-0 px-2 text-[11px] font-medium">
              <span>{invalidLabel}</span>
            </Badge>
          </div>
          <div className="mt-3 flex items-center justify-end gap-1.5">
            <SurfaceIconButton
              type="button"
              size="icon"
              className="touch-target size-11 md:size-9"
              onClick={() => onEdit(workflow)}
              disabled={!isEditable}
              aria-label={editLabel}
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
              aria-label={deleteLabel}
            />
          </div>
        </div>
      )}
    </div>
  );
};

import { Copy, Expand, Save } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { ACTIVITY_LOG_COPY_FEEDBACK_DURATION_MS } from "@/constants/ui";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { useSaveWorkflowExecutionHistory } from "@/features/chat/execution-history/useWorkflowExecutionHistory.persistence";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useTimeoutScheduler } from "@/hooks/useTimeoutScheduler";
import type { SessionId } from "@/types/semantic-types.gen";
import { copyToClipboard } from "@/utils/clipboard";
import { ActivityLogFieldBlock, MAX_CHARS_PER_LINE } from "./ActivityLogFieldBlock";
import { KindBadge, OutcomeBadge } from "./ActivityLogItemBadges";
import { ActivityLogItemDialog } from "./ActivityLogItemDialog";
import { buildActivityLogFields, getActivityLogEntryOutcome, toCopyableActivityLogEntry } from "./activityLogViewModel";

interface ActivityLogItemProps {
  log: ActivityLogEntry;
  bulkAction?: { id: number; type: "expand" | "collapse" };
  highlight?: boolean;
  sessionId?: SessionId | null;
  isTempMode?: boolean;
  onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
  overlayScope?: string;
}

export const ActivityLogItem = ({
  log,
  bulkAction,
  highlight = false,
  sessionId = null,
  isTempMode = false,
  onOverlayOpenChange,
  overlayScope = "inline",
}: ActivityLogItemProps) => {
  const { t } = useTranslation();
  const { handleError, handleSuccess } = useApiErrorHandler("chat");
  const saveWorkflowExecutionHistory = useSaveWorkflowExecutionHistory();
  const [copied, setCopied] = useState(false);
  const copyFeedbackTimer = useTimeoutScheduler();
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const overlayKey = `activity-log-item:${overlayScope}:${log.id}`;
  const canSave = log.kind === "workflow" && log.trace.length > 0 && !isTempMode && sessionId !== null;
  const fields = buildActivityLogFields(log);
  const expandLabel = t("chat.parameters.workflows.debug.expand");
  const collapseLabel = t("chat.parameters.workflows.debug.collapse");
  const outcome = getActivityLogEntryOutcome(log);
  const multilineFieldLabels = useMemo(
    () =>
      new Set(
        fields
          .filter((field) => field.value.includes("\n") || field.value.length > MAX_CHARS_PER_LINE)
          .map((field) => field.label),
      ),
    [fields],
  );
  const lastAppliedBulkActionIdRef = useRef<number | null>(null);
  const [expandedFields, setExpandedFields] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {};
    for (const field of fields) {
      const isMultiline = field.value.includes("\n") || field.value.length > MAX_CHARS_PER_LINE;
      initial[field.label] = !isMultiline;
    }
    return initial;
  });
  const d = new Date(log.timestamp);
  const timestamp = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")}`;
  const fullTimestamp = d.toLocaleString();

  useEffect(() => {
    if (!bulkAction || lastAppliedBulkActionIdRef.current === bulkAction.id) {
      return;
    }
    lastAppliedBulkActionIdRef.current = bulkAction.id;
    const next: Record<string, boolean> = {};
    for (const label of multilineFieldLabels) {
      next[label] = bulkAction.type === "expand";
    }
    setExpandedFields(next);
  }, [bulkAction, multilineFieldLabels]);

  useEffect(() => {
    onOverlayOpenChange?.(overlayKey, isDialogOpen);
    return () => onOverlayOpenChange?.(overlayKey, false);
  }, [isDialogOpen, onOverlayOpenChange, overlayKey]);

  const handleCopy = async () => {
    try {
      await copyToClipboard(JSON.stringify(toCopyableActivityLogEntry(log), null, 2));
      handleSuccess(t("chat.parameters.workflows.debug.copied"));
      setCopied(true);
      copyFeedbackTimer.schedule(() => setCopied(false), ACTIVITY_LOG_COPY_FEEDBACK_DURATION_MS);
    } catch (error) {
      handleError(error, "Failed to copy activity log");
    }
  };

  const handleSave = () => {
    if (log.kind !== "workflow" || sessionId === null) return;
    saveWorkflowExecutionHistory.mutate({ sessionId, timestamp: log.timestamp, trace: log.trace });
  };

  const toggleField = (label: string) => {
    setExpandedFields((current) => ({ ...current, [label]: !current[label] }));
  };

  const borderClass =
    outcome === "fail"
      ? "border-destructive/50 border-l-destructive"
      : outcome === "stopped"
        ? "border-amber-400/50 border-l-amber-400"
        : outcome === "success"
          ? "border-emerald-400/40 border-l-emerald-500"
          : "border-border/60 border-l-border";

  return (
    <div
      className={`rounded border border-border border-l-2 bg-muted/40 p-2 ${borderClass}`}
      data-outcome={highlight ? "fail" : undefined}
    >
      <div className="mb-1 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <KindBadge kind={log.kind} />
          <p className="text-xs text-muted-foreground">{timestamp}</p>
          {outcome !== null && <OutcomeBadge outcome={outcome} />}
        </div>
        <div className="flex items-center gap-1">
          {canSave && (
            <Button
              type="button"
              size="icon-sm"
              variant="ghost"
              onClick={handleSave}
              disabled={saveWorkflowExecutionHistory.isPending}
              aria-label={t("chat.parameters.workflows.debug.save")}
            >
              <Save className="h-3 w-3" />
            </Button>
          )}
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            onClick={() => setIsDialogOpen(true)}
            aria-label={t("chat.parameters.workflows.debug.expandDialog")}
          >
            <Expand className="h-3 w-3" />
          </Button>
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            onClick={handleCopy}
            aria-label={
              copied ? t("chat.parameters.workflows.debug.copied") : t("chat.parameters.workflows.debug.copy")
            }
          >
            <Copy className="h-3 w-3" />
          </Button>
        </div>
      </div>
      {fields.map((field, index) => (
        <ActivityLogFieldBlock
          key={field.label}
          field={field}
          topMarginClass={index === 0 ? "mt-2" : "mt-1"}
          isMultiline={multilineFieldLabels.has(field.label)}
          isExpanded={!!expandedFields[field.label]}
          onToggle={() => toggleField(field.label)}
          collapseLabel={collapseLabel}
          expandLabel={expandLabel}
        />
      ))}

      <ActivityLogItemDialog
        log={log}
        open={isDialogOpen}
        onOpenChange={setIsDialogOpen}
        fullTimestamp={fullTimestamp}
        outcome={outcome}
        copied={copied}
        onCopy={handleCopy}
      />
    </div>
  );
};

import { ChevronsDown, ChevronsUp, Copy, Expand, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ScrollArea } from "@/components/ui/scroll-area";
import { ACTIVITY_LOG_COPY_FEEDBACK_DURATION_MS } from "@/constants/ui";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useTimeoutScheduler } from "@/hooks/useTimeoutScheduler";
import type { SessionId } from "@/types/semantic-types.gen";
import { copyToClipboard } from "@/utils/clipboard";
import { ActivityLogItem } from "./ActivityLogItem";
import { getActivityLogEntryOutcome, toCopyableActivityLogEntry } from "./activityLogViewModel";

interface ActivityLogPanelProps {
  logs: readonly ActivityLogEntry[];
  onClear?: () => void;
  sessionId?: SessionId | null;
  isTempMode?: boolean;
  onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
}

export const ActivityLogPanel = ({
  logs,
  onClear,
  sessionId = null,
  isTempMode = false,
  onOverlayOpenChange,
}: ActivityLogPanelProps) => {
  const { t } = useTranslation();
  const { handleError, handleSuccess } = useApiErrorHandler("chat");
  const [copiedAll, setCopiedAll] = useState(false);
  const copyFeedbackTimer = useTimeoutScheduler();
  const [isExpandedDialogOpen, setIsExpandedDialogOpen] = useState(false);
  const [bulkAction, setBulkAction] = useState<{ id: number; type: "expand" | "collapse" } | undefined>(undefined);
  const [allExpanded, setAllExpanded] = useState(false);

  useEffect(() => {
    onOverlayOpenChange?.("activity-log-expanded", isExpandedDialogOpen);
    return () => onOverlayOpenChange?.("activity-log-expanded", false);
  }, [isExpandedDialogOpen, onOverlayOpenChange]);

  const handleCopyAll = async () => {
    try {
      await copyToClipboard(JSON.stringify(logs.map(toCopyableActivityLogEntry), null, 2));
      handleSuccess(t("chat.parameters.workflows.debug.copied"));
      setCopiedAll(true);
      copyFeedbackTimer.schedule(() => setCopiedAll(false), ACTIVITY_LOG_COPY_FEEDBACK_DURATION_MS);
    } catch (error) {
      handleError(error, "Failed to copy activity logs");
    }
  };

  const applyBulkAction = (type: "expand" | "collapse") => {
    setBulkAction((current) => ({
      id: (current?.id ?? 0) + 1,
      type,
    }));
  };

  const toggleAll = () => {
    const nextType = allExpanded ? "collapse" : "expand";
    applyBulkAction(nextType);
    setAllExpanded(!allExpanded);
  };

  const controls = (
    <div className="flex items-center gap-1">
      <Button
        type="button"
        size="icon-sm"
        variant="ghost"
        onClick={toggleAll}
        aria-label={
          allExpanded
            ? t("chat.parameters.workflows.debug.collapseAll")
            : t("chat.parameters.workflows.debug.expandAll")
        }
      >
        {allExpanded ? <ChevronsUp className="h-3 w-3" /> : <ChevronsDown className="h-3 w-3" />}
      </Button>
      <Button
        type="button"
        size="icon-sm"
        variant="ghost"
        onClick={handleCopyAll}
        aria-label={
          copiedAll ? t("chat.parameters.workflows.debug.copied") : t("chat.parameters.workflows.debug.copyAll")
        }
      >
        <Copy className="h-3 w-3" />
      </Button>
      <Button
        type="button"
        size="icon-sm"
        variant="ghost"
        onClick={onClear}
        disabled={logs.length === 0}
        aria-label={t("chat.parameters.workflows.debug.clear")}
      >
        <Trash2 className="h-3 w-3" />
      </Button>
    </div>
  );

  return (
    <div className="flex h-full min-h-0 flex-col rounded border border-border/70 p-2">
      <div className="mb-2 flex items-center justify-end gap-1">
        <Button
          type="button"
          size="icon-sm"
          variant="ghost"
          onClick={() => setIsExpandedDialogOpen(true)}
          aria-label={t("chat.parameters.workflows.debug.expandDialog")}
        >
          <Expand className="h-3 w-3" />
        </Button>
        {controls}
      </div>

      {logs.length === 0 ? (
        <div className="flex flex-1 items-center justify-center rounded-md border border-dashed border-border/70 px-4 py-6 text-center text-xs text-muted-foreground">
          {t("chat.parameters.workflows.debug.empty")}
        </div>
      ) : (
        <ScrollArea className="min-h-0 flex-1">
          <div className="space-y-2">
            {logs
              .slice()
              .reverse()
              .map((log) => (
                <ActivityLogItem
                  key={log.id}
                  log={log}
                  bulkAction={bulkAction}
                  highlight={getActivityLogEntryOutcome(log) === "fail"}
                  sessionId={sessionId}
                  isTempMode={isTempMode}
                  onOverlayOpenChange={onOverlayOpenChange}
                  overlayScope="inline"
                />
              ))}
          </div>
        </ScrollArea>
      )}

      <Dialog open={isExpandedDialogOpen} onOpenChange={setIsExpandedDialogOpen}>
        {/* lint: dialog-purpose - detail; lint: modal-template-exempt - expanded log inspector owns dense toolbar and fixed-height virtual body */}
        <DialogContent className="h-[85vh] w-[min(96vw,90rem)] max-w-none p-0" headerActions={controls}>
          <DialogHeader className="border-b border-border px-4 py-3">
            <DialogTitle>{t("chat.parameters.workflows.debug.title")}</DialogTitle>
          </DialogHeader>
          <div className="h-[calc(85vh-3.5rem)] p-4">
            <ScrollArea className="h-full">
              <div className="space-y-2">
                {logs
                  .slice()
                  .reverse()
                  .map((log) => (
                    <ActivityLogItem
                      key={`${log.id}:dialog`}
                      log={log}
                      bulkAction={bulkAction}
                      highlight={getActivityLogEntryOutcome(log) === "fail"}
                      sessionId={sessionId}
                      isTempMode={isTempMode}
                      onOverlayOpenChange={onOverlayOpenChange}
                      overlayScope="expanded"
                    />
                  ))}
              </div>
            </ScrollArea>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
};

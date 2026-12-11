import { Copy } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { ScrollArea } from "@/components/ui/scroll-area";
import type { ActivityLogEntry } from "@/features/chat/activityLog/types";
import { KindBadge, OutcomeBadge, type OutcomeValue } from "./ActivityLogItemBadges";
import { getLabelColorClass, getRowToneClass } from "./activityLogFieldStyles";
import { buildActivityLogFields } from "./activityLogViewModel";

const ActivityLogItemDialogContent = ({ log }: { log: ActivityLogEntry }) => {
  const fields = buildActivityLogFields(log);
  return (
    <ScrollArea className="h-full">
      <div className="space-y-1 p-4">
        {fields.map((field) => {
          const rowToneClass = getRowToneClass(field);
          const labelColorClass = getLabelColorClass(field);
          return (
            <div key={field.label} className={`rounded p-1.5 ${rowToneClass}`}>
              <p className={`mb-1 min-w-0 font-mono text-xs font-semibold ${labelColorClass}`}>{field.label}</p>
              <pre className="min-w-0 whitespace-pre-wrap break-all rounded bg-background/85 p-1 text-xs leading-4">
                {field.value}
              </pre>
            </div>
          );
        })}
      </div>
    </ScrollArea>
  );
};

interface ActivityLogItemDialogProps {
  log: ActivityLogEntry;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  fullTimestamp: string;
  outcome: OutcomeValue | null;
  copied: boolean;
  onCopy: () => void;
}

export const ActivityLogItemDialog = ({
  log,
  open,
  onOpenChange,
  fullTimestamp,
  outcome,
  copied,
  onCopy,
}: ActivityLogItemDialogProps) => {
  const { t } = useTranslation();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {/* lint: dialog-purpose - detail; lint: modal-template-exempt - dense log inspector owns compact status header and fixed-height body */}
      <DialogContent
        className="h-[80vh] w-[min(96vw,48rem)] max-w-none p-0"
        headerActions={
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            onClick={onCopy}
            aria-label={
              copied ? t("chat.parameters.workflows.debug.copied") : t("chat.parameters.workflows.debug.copy")
            }
          >
            <Copy className="h-3 w-3" />
          </Button>
        }
      >
        <DialogHeader className="border-b border-border px-4 py-3">
          <div className="flex items-center gap-2">
            <KindBadge kind={log.kind} />
            <DialogTitle className="text-sm font-medium">{fullTimestamp}</DialogTitle>
            {outcome !== null && <OutcomeBadge outcome={outcome} />}
          </div>
        </DialogHeader>
        <div className="h-[calc(80vh-3.5rem)]">
          <ActivityLogItemDialogContent log={log} />
        </div>
      </DialogContent>
    </Dialog>
  );
};

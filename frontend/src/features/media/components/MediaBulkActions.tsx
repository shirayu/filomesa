import { Trash2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { MediaConfirmAction } from "../types/mediaActions";

interface MediaBulkActionsProps {
  orphanedCount: number;
  pendingCount: number;
  onConfirmAction: (action: MediaConfirmAction) => void;
}

export function MediaBulkActions({ orphanedCount, pendingCount, onConfirmAction }: MediaBulkActionsProps) {
  const { t } = useTranslation();
  if (orphanedCount === 0 && pendingCount === 0) return null;

  return (
    <div className="flex flex-wrap gap-2 mb-4">
      {orphanedCount > 0 && (
        <Button
          variant="outline"
          size="sm"
          onClick={() => onConfirmAction({ kind: "cleanupUnused", count: orphanedCount })}
        >
          <Trash2 className="h-4 w-4 mr-1" />
          {t("media.actions.cleanupUnused", { count: orphanedCount })}
        </Button>
      )}
      {pendingCount > 0 && (
        <Button
          variant="outline"
          size="sm"
          onClick={() => onConfirmAction({ kind: "cleanupPending", count: pendingCount })}
        >
          <Trash2 className="h-4 w-4 mr-1" />
          {t("media.actions.cleanupPending", { count: pendingCount })}
        </Button>
      )}
    </div>
  );
}

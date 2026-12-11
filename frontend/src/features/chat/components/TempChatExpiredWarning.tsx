import type { TFunction } from "i18next";
import { AlertTriangle } from "lucide-react";

export interface TempChatExpiredWarningProps {
  retentionHours: number;
  t: TFunction;
}

const getWarningText = (retentionHours: number, t: TFunction): string =>
  retentionHours === 1
    ? t("chat.attachment.tempChatExpiredWarningOne", { count: retentionHours })
    : t("chat.attachment.tempChatExpiredWarningOther", { count: retentionHours });

export const TempChatExpiredWarning = ({ retentionHours, t }: TempChatExpiredWarningProps) => (
  <div
    className="mb-2 flex items-center gap-2 rounded-md border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800 dark:border-amber-900/30 dark:bg-amber-950/20 dark:text-amber-400"
    role="alert"
    id="tempchat-expired-warning"
  >
    <AlertTriangle className="h-4 w-4 shrink-0 text-amber-600 dark:text-amber-500" />
    <span>{getWarningText(retentionHours, t)}</span>
  </div>
);

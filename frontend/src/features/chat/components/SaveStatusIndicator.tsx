import { CheckCircle2, Loader2, RotateCcw, WifiOff, XCircle } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import type { ChatSaveStatus } from "@/features/chat/facade/chatSaveStatus";

interface SaveStatusIndicatorProps {
  status: ChatSaveStatus;
  onRetry?: () => void;
}

export const SaveStatusIndicator = ({ status, onRetry }: SaveStatusIndicatorProps) => {
  const { t } = useTranslation();

  if (status === "idle") {
    return null;
  }

  return (
    <div className="flex items-center gap-2 text-sm px-3 py-2 rounded-md bg-background/95 backdrop-blur shadow-md">
      {status === "saving" && (
        <>
          <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
          <span className="text-muted-foreground">{t("chat.save.saving")}</span>
        </>
      )}
      {status === "saved" && (
        <>
          <CheckCircle2 className="h-4 w-4 text-green-600" />
          <span className="text-green-600">{t("chat.save.saved")}</span>
        </>
      )}
      {status === "error" && (
        <>
          <XCircle className="h-4 w-4 text-destructive" />
          <span className="text-destructive">{t("chat.save.failedRetryable")}</span>
          <Button type="button" size="sm" variant="outline" className="h-7 gap-1.5 px-2" onClick={onRetry}>
            <RotateCcw className="h-3.5 w-3.5" />
            {t("chat.save.retry")}
          </Button>
        </>
      )}
      {status === "offline" && (
        <>
          <WifiOff className="h-4 w-4 text-muted-foreground" />
          <span className="text-muted-foreground">{t("chat.save.offlineRetry")}</span>
          <Button type="button" size="sm" variant="outline" className="h-7 gap-1.5 px-2" onClick={onRetry}>
            <RotateCcw className="h-3.5 w-3.5" />
            {t("chat.save.retry")}
          </Button>
        </>
      )}
      {status === "unsaved" && (
        <>
          <XCircle className="h-4 w-4 text-destructive" />
          <span className="text-destructive">{t("chat.save.unsaved")}</span>
        </>
      )}
    </div>
  );
};

import { Archive, Download, RefreshCw } from "lucide-react";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { useNotificationActions } from "@/hooks/useNotifications";
import { useExportAllSessionsJob } from "./useExportAllSessionsJob";

export const ExportAllSessionsControl = () => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const completionNotificationRef = useRef<string | null>(null);
  const errorNotificationRef = useRef<unknown>(null);
  const {
    jobId,
    status,
    phase,
    start,
    download,
    retryPolling,
    startError,
    pollingError,
    isStarting,
    isBusy,
    canDownload,
  } = useExportAllSessionsJob();

  useEffect(() => {
    if (!jobId || (phase !== "done" && phase !== "partial")) return;
    const notificationKey = `${jobId}:${status?.error ?? "complete"}`;
    if (completionNotificationRef.current === notificationKey) return;
    completionNotificationRef.current = notificationKey;
    const completionMessage =
      phase === "partial" ? t("chat.sessions.exportAllPartialSuccess") : t("chat.sessions.exportAllReady");
    notify({
      kind: "user-message",
      level: phase === "partial" ? "warning" : "success",
      source: "chat",
      message: completionMessage,
    });
  }, [jobId, notify, phase, status?.error, t]);

  useEffect(() => {
    const error = startError ?? pollingError;
    if (!error || errorNotificationRef.current === error) return;
    errorNotificationRef.current = error;
    notify({ kind: "user-message", level: "error", source: "chat", message: t("chat.sessions.exportAllError") });
  }, [notify, pollingError, startError, t]);

  const handleDownload = async () => {
    try {
      await download();
      notify({
        kind: "user-message",
        level: "success",
        source: "chat",
        message: t("chat.sessions.exportAllDownloaded"),
      });
    } catch {
      notify({ kind: "user-message", level: "error", source: "chat", message: t("chat.sessions.exportAllError") });
    }
  };

  const handleStart = () => {
    void start();
  };

  return (
    <div className="flex flex-wrap items-center gap-2" data-testid="export-all-sessions-control">
      <Button type="button" variant="outline" onClick={handleStart} disabled={isBusy} aria-busy={isStarting}>
        <Archive className="mr-2 h-4 w-4" />
        {isStarting ? t("chat.sessions.exportAllStarting") : t("chat.sessions.exportAll")}
      </Button>
      {phase === "pending" || phase === "running" ? (
        <div className="flex items-center gap-2 text-xs text-muted-foreground" role="status" aria-live="polite">
          <span>
            {phase === "pending" ? t("chat.sessions.exportAllPending") : t("chat.sessions.exportAllProgress")}
          </span>
          <span className="h-1.5 w-12 overflow-hidden rounded-full bg-muted" aria-hidden="true">
            <span className="block h-full w-1/2 animate-pulse rounded-full bg-primary" />
          </span>
        </div>
      ) : null}
      {phase === "polling-error" ? (
        <div className="flex items-center gap-2 text-xs text-destructive" role="alert">
          <span>{t("chat.sessions.exportAllPollingError")}</span>
          <Button type="button" variant="ghost" size="sm" onClick={() => void retryPolling()}>
            <RefreshCw className="mr-1 h-3 w-3" />
            {t("common.actions.retry")}
          </Button>
        </div>
      ) : null}
      {phase === "failed" ? (
        <span className="text-xs text-destructive" role="alert">
          {t("chat.sessions.exportAllFailed")}
        </span>
      ) : null}
      {phase === "partial" ? (
        <span className="text-xs text-warning-foreground" role="alert">
          {t("chat.sessions.exportAllPartialWarning")}
        </span>
      ) : null}
      {canDownload ? (
        <Button type="button" variant="default" onClick={() => void handleDownload()}>
          <Download className="mr-2 h-4 w-4" />
          {t("chat.sessions.exportAllDownload")}
        </Button>
      ) : null}
    </div>
  );
};

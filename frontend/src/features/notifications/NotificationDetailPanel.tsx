import { Check, Copy } from "lucide-react";
import { type ReactNode, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/ui/button";
import { copyToClipboard } from "@/utils/clipboard";
import type { NotificationDetailViewModel } from "./notificationDetailViewModel";

const DetailRow = ({ label, children }: { label: string; children: ReactNode }) => (
  <tr className="border-b border-border/50 last:border-b-0">
    <td className="whitespace-nowrap py-1 pr-3 align-top font-medium text-muted-foreground">{label}</td>
    <td className="py-1">{children}</td>
  </tr>
);

const TrackingDetails = ({ viewModel }: { viewModel: NotificationDetailViewModel }) => {
  const { t } = useTranslation();
  const [copiedField, setCopiedField] = useState<string | null>(null);
  const fields = [
    { key: "errorId", label: "Error ID", value: viewModel.errorId, shorten: false },
    { key: "requestCorrelationId", label: "Request ID", value: viewModel.requestCorrelationId, shorten: true },
    { key: "actionId", label: "Action ID", value: viewModel.actionId, shorten: true },
    { key: "sessionId", label: "Session ID", value: viewModel.sessionId, shorten: true },
    { key: "timestamp", label: "Timestamp", value: viewModel.timestamp, shorten: false },
  ].filter((field) => field.value !== undefined && field.value !== null);
  const showDebug = import.meta.env.DEV && viewModel.debug;

  if (fields.length === 0 && !showDebug) return null;

  const shorten = (value: string): string => (value.length > 16 ? `${value.slice(0, 8)}…${value.slice(-8)}` : value);
  const copyField = async (key: string, value: string): Promise<void> => {
    try {
      await copyToClipboard(value);
      setCopiedField(key);
    } catch (error) {
      console.error("Failed to copy notification tracking value", error);
    }
  };

  return (
    <div data-testid="notification-tracking-details" className="mt-2 min-w-0 space-y-1 text-xs text-muted-foreground">
      {fields.map(({ key, label, value, shorten: shouldShorten }) => (
        <div key={key} className="flex min-w-0 flex-wrap items-center gap-2">
          <span className="shrink-0 font-medium">{label}:</span>
          <code className="min-w-0 flex-1 break-all" data-testid={`notification-tracking-value-${key}`}>
            {shouldShorten ? shorten(String(value)) : String(value)}
          </code>
          <Button
            type="button"
            size="icon-sm"
            variant="ghost"
            className="shrink-0"
            onClick={() => void copyField(key, String(value))}
            aria-label={
              copiedField === key
                ? t("notifications.center.copied", { label })
                : t("notifications.center.copy", { label })
            }
            title={t("notifications.center.copy", { label })}
            data-testid={`notification-tracking-copy-${key}`}
          >
            {copiedField === key ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          </Button>
        </div>
      ))}
      {showDebug ? (
        <pre className="whitespace-pre-wrap break-words rounded-md bg-muted p-2 font-mono">
          {JSON.stringify(viewModel.debug, null, 2)}
        </pre>
      ) : null}
    </div>
  );
};

export const NotificationDetailPanel = ({ viewModel }: { viewModel: NotificationDetailViewModel }) => {
  const { t } = useTranslation();

  return (
    <div data-testid="notification-detail-panel" className="space-y-1">
      <table className="w-full text-sm">
        <tbody>
          <DetailRow label={t("notifications.center.detailPanel.message")}>{viewModel.message}</DetailRow>
          {viewModel.code ? (
            <DetailRow label={t("notifications.center.detailPanel.code")}>{viewModel.code}</DetailRow>
          ) : null}
          {viewModel.reason ? (
            <DetailRow label={t("notifications.center.detailPanel.reason")}>{viewModel.reason}</DetailRow>
          ) : null}
          {viewModel.detail ? (
            <DetailRow label={t("notifications.center.detailPanel.detail")}>
              <span className="whitespace-pre-wrap break-words font-mono text-xs">{viewModel.detail}</span>
            </DetailRow>
          ) : null}
          {viewModel.context ? (
            <DetailRow label={t("notifications.center.detailPanel.context")}>
              <pre className="whitespace-pre-wrap break-words font-mono text-xs">
                {JSON.stringify(viewModel.context, null, 2)}
              </pre>
            </DetailRow>
          ) : null}
          {viewModel.retryable !== undefined ? (
            <DetailRow label={t("notifications.center.detailPanel.retryable")}>{String(viewModel.retryable)}</DetailRow>
          ) : null}
        </tbody>
      </table>
      <TrackingDetails viewModel={viewModel} />
    </div>
  );
};

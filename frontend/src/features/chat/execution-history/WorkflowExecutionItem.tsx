import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import type { WorkflowExecutionLogEntry } from "./usecases";
import {
  formatExecutionSummary,
  formatExecutionTimestamp,
  getExecutionStatusBadgeClassName,
} from "./workflowExecutionViewModel";

interface WorkflowExecutionItemProps {
  entry: WorkflowExecutionLogEntry;
  isDetailsOpen: boolean;
  onDetailsOpenChange: (open: boolean) => void;
}

const FieldRow = ({ label, value }: { label: string; value: string | number | null | undefined }) => (
  <div className="grid grid-cols-[88px_minmax(0,1fr)] gap-2 text-xs">
    <dt className="text-muted-foreground">{label}</dt>
    <dd className="min-w-0 break-all text-foreground">{value ?? "-"}</dd>
  </div>
);

export const WorkflowExecutionItem = ({ entry, isDetailsOpen, onDetailsOpenChange }: WorkflowExecutionItemProps) => {
  const { t } = useTranslation();
  const { execution_record: record, step_records: steps = [] } = entry;
  const summaryText = useMemo(() => formatExecutionSummary(record.summary), [record.summary]);
  const isErrorState = record.status === "failed" || Boolean(record.error_code);
  const statusLabel =
    record.status === "started"
      ? t("chat.parameters.workflows.execution.status.started")
      : record.status === "completed"
        ? t("chat.parameters.workflows.execution.status.completed")
        : record.status === "failed"
          ? t("chat.parameters.workflows.execution.status.failed")
          : t("chat.parameters.workflows.execution.status.stopped");

  return (
    <article
      className={`rounded-lg border border-border p-3 ${isErrorState ? "border-red-200 bg-red-50/40" : "bg-card"}`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline" className={getExecutionStatusBadgeClassName(record.status)}>
              {statusLabel}
            </Badge>
            <span className="truncate text-sm font-medium text-foreground">{record.workflow_id}</span>
          </div>
          <p className="text-xs text-muted-foreground">
            {t("chat.parameters.workflows.execution.fields.startedAt")}: {formatExecutionTimestamp(record.started_at)}
          </p>
        </div>
        <div className="text-right text-[11px] text-muted-foreground">{record.run_id}</div>
      </div>

      <dl className="mt-3 space-y-2">
        <FieldRow label={t("chat.parameters.workflows.execution.fields.executionId")} value={record.execution_id} />
        <FieldRow label={t("chat.parameters.workflows.execution.fields.eventId")} value={record.event_id} />
        <FieldRow label={t("chat.parameters.workflows.execution.fields.trigger")} value={record.trigger} />
        <FieldRow label={t("chat.parameters.workflows.execution.fields.emissionIndex")} value={record.emission_index} />
        <FieldRow
          label={t("chat.parameters.workflows.execution.fields.endedAt")}
          value={formatExecutionTimestamp(record.ended_at)}
        />
        <FieldRow label={t("chat.parameters.workflows.execution.fields.errorCode")} value={record.error_code} />
      </dl>

      {summaryText ? (
        <div className="mt-3 space-y-1">
          <h4 className="text-xs font-medium text-foreground">
            {t("chat.parameters.workflows.execution.summaryTitle")}
          </h4>
          <pre className="overflow-x-auto rounded-md bg-muted/60 p-3 text-[11px] leading-relaxed text-foreground">
            {summaryText}
          </pre>
        </div>
      ) : null}

      <details
        className="mt-3 rounded-md border border-border/70 bg-background/80"
        open={isDetailsOpen}
        onToggle={(event) => onDetailsOpenChange(event.currentTarget.open)}
      >
        <summary className="cursor-pointer list-none px-3 py-2 text-xs font-medium text-foreground">
          {t("chat.parameters.workflows.execution.stepsTitle", { count: steps.length })}
        </summary>
        <div className="space-y-3 border-t border-border/70 px-3 py-3">
          {steps.length === 0 ? (
            <p className="text-xs text-muted-foreground">{t("chat.parameters.workflows.execution.noSteps")}</p>
          ) : (
            steps.map((step) => (
              <section
                key={`${step.execution_id}-${step.step_index}`}
                className="rounded-md border border-border/70 p-3"
              >
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <p className="text-xs font-medium text-foreground">
                    {t("chat.parameters.workflows.execution.stepTitle", { index: step.step_index })}
                  </p>
                  {step.error_code ? (
                    <Badge variant="outline" className="border-red-200 bg-red-50 text-red-700">
                      {step.error_code}
                    </Badge>
                  ) : null}
                </div>
                <dl className="space-y-2">
                  <FieldRow label={t("chat.parameters.workflows.execution.fields.stepId")} value={step.step_id} />
                  <FieldRow label={t("chat.parameters.workflows.execution.fields.stepType")} value={step.step_type} />
                  <FieldRow label={t("chat.parameters.workflows.execution.fields.control")} value={step.control} />
                  <FieldRow
                    label={t("chat.parameters.workflows.execution.fields.startedAt")}
                    value={formatExecutionTimestamp(step.started_at)}
                  />
                  <FieldRow
                    label={t("chat.parameters.workflows.execution.fields.endedAt")}
                    value={formatExecutionTimestamp(step.ended_at)}
                  />
                  <FieldRow label={t("chat.parameters.workflows.execution.fields.errorCode")} value={step.error_code} />
                </dl>
              </section>
            ))
          )}
        </div>
      </details>
    </article>
  );
};

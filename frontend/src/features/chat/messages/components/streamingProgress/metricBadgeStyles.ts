export type MetricStatus = "idle" | "active" | "done";

const metricBadgeBaseClassName =
  "h-6 w-28 justify-center px-2 text-[11px] font-mono tabular-nums transition-colors duration-200";

const metricBadgeStatusClassName: Record<MetricStatus, string> = {
  idle: "border-border bg-muted text-foreground",
  active: "border-primary bg-primary text-primary-foreground",
  done: "border-emerald-600 bg-emerald-600 text-white dark:border-emerald-500 dark:bg-emerald-500 dark:text-emerald-950",
};

export const getMetricBadgeClassName = (status: MetricStatus): string =>
  `${metricBadgeBaseClassName} ${metricBadgeStatusClassName[status]}`;

import { Loader2 } from "lucide-react";
import { type ModelStartupDetail, startupProgressPercent } from "@/hooks/resources/runningModelsFrame";
import { useLoadingElapsedMs } from "@/hooks/resources/useRunningModels";
import { formatElapsed } from "@/lib/durationFormat";
import { trustedDurationMilliseconds, type WireModelId } from "@/types/semantic-types.gen";

type Translate = (key: string, options?: Record<string, string>) => string;

export type ModelStatusState = "starting" | "running" | "paused" | "stopped";

/** Status glyph that distinguishes starting, running, paused, and stopped by shape and accessible name. */
export const ModelStatusGlyph = ({ state, t }: { state: ModelStatusState; t: Translate }) => {
  if (state === "starting") {
    const label = t("chat.models.statusStarting");
    return (
      <span role="img" aria-label={label} title={label} data-testid="model-status-starting">
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
      </span>
    );
  }
  const label =
    state === "running"
      ? t("chat.models.statusRunning")
      : state === "paused"
        ? t("chat.models.statusPaused")
        : t("chat.models.statusStopped");
  const glyph = state === "running" ? "🟢" : state === "paused" ? "🟡" : "💤";
  return (
    <span role="img" aria-label={label} title={label} data-testid={`model-status-${state}`}>
      {glyph}
    </span>
  );
};

/** Compact startup label for dropdown rows; the upstream message is never shown here. */
export const ModelStartupRowStatus = ({ startup, t }: { startup: ModelStartupDetail; t: Translate }) => (
  <span
    data-testid="model-startup-row"
    className="flex min-w-0 items-center gap-1 text-xs leading-4 text-muted-foreground"
  >
    <span className="truncate">{t("chat.models.statusStarting")}</span>
    {startup.progressFraction !== null ? (
      <span className="shrink-0 tabular-nums">{startupProgressPercent(startup.progressFraction)}%</span>
    ) : null}
  </span>
);

/** Elapsed startup time under the power switch; state announcements stay screen-reader-only. */
export const ModelStartupElapsedTimer = ({
  modelId,
  startup,
  t,
}: {
  modelId: WireModelId;
  startup: ModelStartupDetail;
  t: Translate;
}) => {
  const label = t("chat.models.statusStarting");
  const elapsedMs = useLoadingElapsedMs(modelId);
  return (
    <>
      <span role="status" aria-live="polite" className="sr-only">
        {startup.message === null ? label : `${label}: ${startup.message}`}
      </span>
      {elapsedMs !== null ? (
        <span
          data-testid="model-startup-elapsed"
          className="pointer-events-none absolute left-1/2 top-full -translate-x-1/2 whitespace-nowrap text-xs leading-4 tabular-nums text-muted-foreground"
        >
          {t("chat.models.startupElapsed", { time: formatElapsed(trustedDurationMilliseconds(elapsedMs)) })}
        </span>
      ) : null}
    </>
  );
};

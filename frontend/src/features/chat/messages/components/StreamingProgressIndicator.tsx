import { Loader2 } from "lucide-react";
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { formatElapsed, formatSeconds } from "@/lib/durationFormat";
import type { Message } from "@/types/chat";
import { type DurationMilliseconds, parseDurationMilliseconds } from "@/types/semantic-types.gen";
import { getMetricBadgeClassName } from "./streamingProgress/metricBadgeStyles";
import { useStreamingProgressMetrics } from "./streamingProgress/useStreamingProgressMetrics";

interface StreamingProgressIndicatorProps {
  content: string;
  reasoningText: string;
  isStreaming: boolean;
  message: Message;
  showAfterCompletion: boolean;
}

type CompletedMetrics = {
  ttftMs: DurationMilliseconds | null;
  reasoningElapsedMs: DurationMilliseconds | null;
  durationMs: DurationMilliseconds | null;
  speed: string;
};

const getCompletedMetrics = (message: Message): CompletedMetrics | null => {
  const telemetry = message.generation_telemetry;
  const result = message.generation_result;
  if (!telemetry) {
    return null;
  }

  const completedDuration =
    telemetry.started_at && telemetry.completed_at
      ? parseDurationMilliseconds(new Date(telemetry.completed_at).getTime() - new Date(telemetry.started_at).getTime())
      : null;

  if (completedDuration === null && telemetry.time_to_first_token_ms === undefined) {
    return null;
  }

  const completionTokens = result?.token_usage?.completion_tokens;
  const speed =
    completedDuration && completedDuration > 0 && completionTokens
      ? (completionTokens / (completedDuration / 1000)).toFixed(2)
      : "--";

  return {
    ttftMs:
      telemetry.time_to_first_token_ms != null ? parseDurationMilliseconds(telemetry.time_to_first_token_ms) : null,
    reasoningElapsedMs: null,
    durationMs: completedDuration,
    speed,
  };
};

interface StreamingBadgeContentProps {
  ttftMs: DurationMilliseconds | null;
  reasoningElapsedMs: DurationMilliseconds | null;
  phaseElapsedMs: DurationMilliseconds;
  formattedSpeed: string;
  hasFirstToken: boolean;
  isReasoningCompleted: boolean;
}

const StreamingBadgeContent = ({
  ttftMs,
  reasoningElapsedMs,
  phaseElapsedMs,
  formattedSpeed,
  hasFirstToken,
  isReasoningCompleted,
}: StreamingBadgeContentProps) => {
  const { t } = useTranslation();
  const ttftStatus = ttftMs !== null ? "done" : "active";
  const reasoningStatus = reasoningElapsedMs === null ? "idle" : isReasoningCompleted ? "done" : "active";
  const generationStatus = "active";
  const speedStatus = hasFirstToken ? "active" : "idle";

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Badge variant="secondary" className="h-6 gap-1.5 px-2 text-[11px] font-medium">
        <Loader2 className="h-3 w-3 animate-spin text-primary" aria-hidden />
        {hasFirstToken ? t("chat.generation.generating") : t("chat.generation.modelLoading")}
      </Badge>
      <Badge variant="outline" className={getMetricBadgeClassName(ttftStatus)}>
        {t("chat.generation.ttft", { time: ttftMs !== null ? formatSeconds(ttftMs) : "--" })}
      </Badge>
      <Badge variant="outline" className={getMetricBadgeClassName(reasoningStatus)}>
        {t("chat.generation.reasoningElapsed", {
          time: reasoningElapsedMs !== null ? formatElapsed(reasoningElapsedMs) : "--:--",
        })}
      </Badge>
      <Badge variant="outline" className={getMetricBadgeClassName(generationStatus)}>
        {hasFirstToken
          ? t("chat.generation.generationElapsed", { time: formatElapsed(phaseElapsedMs) })
          : t("chat.generation.elapsed", { time: formatElapsed(phaseElapsedMs) })}
      </Badge>
      <Badge variant="outline" className={getMetricBadgeClassName(speedStatus)}>
        {hasFirstToken
          ? t("chat.generation.speed", { speed: formattedSpeed, unit: t("chat.generation.chunksPerSecond") })
          : t("chat.generation.speed", { speed: "--", unit: t("chat.generation.chunksPerSecond") })}
      </Badge>
    </div>
  );
};

const CompletedBadgeContent = ({ metrics }: { metrics: CompletedMetrics }) => {
  const { t } = useTranslation();

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <Badge variant="secondary" className="h-6 gap-1.5 px-2 text-[11px] font-medium">
        {t("chat.generation.completed")}
      </Badge>
      <Badge variant="outline" className={getMetricBadgeClassName("done")}>
        {t("chat.generation.ttft", {
          time: metrics.ttftMs !== null ? formatSeconds(metrics.ttftMs) : "--",
        })}
      </Badge>
      <Badge
        variant="outline"
        className={getMetricBadgeClassName(metrics.reasoningElapsedMs === null ? "idle" : "done")}
      >
        {t("chat.generation.reasoningElapsed", {
          time: metrics.reasoningElapsedMs !== null ? formatElapsed(metrics.reasoningElapsedMs) : "--:--",
        })}
      </Badge>
      <Badge variant="outline" className={getMetricBadgeClassName(metrics.durationMs === null ? "idle" : "done")}>
        {metrics.durationMs !== null
          ? t("chat.generation.generationElapsed", { time: formatElapsed(metrics.durationMs) })
          : t("chat.generation.generationElapsed", { time: "--:--" })}
      </Badge>
      <Badge variant="outline" className={getMetricBadgeClassName("done")}>
        {t("chat.generation.speed", {
          speed: metrics.speed,
          unit: t("chat.generation.tokensPerSecond"),
        })}
      </Badge>
    </div>
  );
};

export const StreamingProgressIndicator = ({
  content,
  reasoningText,
  isStreaming,
  message,
  showAfterCompletion,
}: StreamingProgressIndicatorProps) => {
  const metrics = useStreamingProgressMetrics({
    content,
    reasoningText,
    isStreaming,
  });
  const completedMetrics = useMemo(() => getCompletedMetrics(message), [message]);

  if (isStreaming && metrics.isVisible) {
    return (
      <StreamingBadgeContent
        ttftMs={metrics.ttftMs}
        reasoningElapsedMs={metrics.reasoningElapsedMs}
        phaseElapsedMs={metrics.phaseElapsedMs}
        formattedSpeed={metrics.formattedSpeed}
        hasFirstToken={metrics.hasFirstToken}
        isReasoningCompleted={metrics.isReasoningCompleted}
      />
    );
  }

  if (showAfterCompletion && completedMetrics) {
    return <CompletedBadgeContent metrics={completedMetrics} />;
  }

  return null;
};

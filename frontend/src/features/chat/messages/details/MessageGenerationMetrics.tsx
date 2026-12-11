import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useDateTime } from "@/lib/datetime";
import type { PartTelemetryOutput } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import {
  type DurationMilliseconds,
  type PartId,
  parseDurationMilliseconds,
  parsePartId,
} from "@/types/semantic-types.gen";

interface MessageGenerationMetricsProps {
  message: Message;
}

const noDuration = (): DurationMilliseconds | null => null;

const partDurationMs = (p: PartTelemetryOutput): DurationMilliseconds | null => {
  if (!p.generated_started_at || !p.generated_completed_at) return null;
  return parseDurationMilliseconds(
    new Date(p.generated_completed_at).getTime() - new Date(p.generated_started_at).getTime(),
  );
};

const parseTelemetryPartId = (value: PartId | string): PartId | null => {
  try {
    // lint: closed-contract-boundary-exempt - generated parsePartId helper takes a raw string parameter
    return parsePartId(value);
  } catch {
    return null;
  }
};

const extractPartIds = (parts: Message["parts"], type: string): Set<PartId> => {
  const ids = new Set<PartId>();
  for (const part of parts ?? []) {
    if (part.type !== type || !("id" in part) || typeof part.id !== "string") continue;
    const partId = parseTelemetryPartId(part.id);
    if (partId !== null) ids.add(partId);
  }
  return ids;
};

const parsePartTelemetryMap = (
  partTelemetry: Record<string, PartTelemetryOutput>,
): Map<PartId, PartTelemetryOutput> => {
  const telemetry = new Map<PartId, PartTelemetryOutput>();
  for (const [id, value] of Object.entries(partTelemetry)) {
    const partId = parseTelemetryPartId(id);
    if (partId !== null) telemetry.set(partId, value);
  }
  return telemetry;
};

const computeAnswerDurationMs = (
  partTelemetry: ReadonlyMap<PartId, PartTelemetryOutput>,
  textPartIds: ReadonlySet<PartId>,
): DurationMilliseconds | null => {
  for (const [id, telemetry] of partTelemetry) {
    if (textPartIds.has(id)) return partDurationMs(telemetry);
  }
  return null;
};

const computeReasoningTotalMs = (
  partTelemetry: ReadonlyMap<PartId, PartTelemetryOutput>,
  reasoningPartIds: ReadonlySet<PartId>,
): DurationMilliseconds | null => {
  let total: number | null = null;
  for (const [id, telemetry] of partTelemetry) {
    if (reasoningPartIds.has(id)) {
      const d = partDurationMs(telemetry);
      if (d !== null) total = (total ?? 0) + d;
    }
  }
  return total === null ? null : parseDurationMilliseconds(total);
};

/**
 * Displays timing and throughput metrics for a message generation cycle.
 */
export const MessageGenerationMetrics = ({ message }: MessageGenerationMetricsProps) => {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();
  const { generationDurationMs, tokensPerSecond } = useMemo<{
    generationDurationMs: DurationMilliseconds | null;
    tokensPerSecond: string | null;
  }>(() => {
    if (
      !message.generation_telemetry?.started_at ||
      !message.generation_telemetry?.completed_at ||
      !message.generation_result?.token_usage?.completion_tokens
    ) {
      return { generationDurationMs: noDuration(), tokensPerSecond: null };
    }

    const duration = parseDurationMilliseconds(
      new Date(message.generation_telemetry.completed_at).getTime() -
        new Date(message.generation_telemetry.started_at).getTime(),
    );
    const tps =
      duration > 0 ? (message.generation_result.token_usage.completion_tokens / (duration / 1000)).toFixed(2) : null;

    return { generationDurationMs: duration, tokensPerSecond: tps };
  }, [
    message.generation_result?.token_usage?.completion_tokens,
    message.generation_telemetry?.completed_at,
    message.generation_telemetry?.started_at,
  ]);

  const partMetrics = useMemo(() => {
    const partTelemetry = message.generation_telemetry?.part_telemetry;
    const transitionTelemetry = message.generation_telemetry?.transition_telemetry;

    if (!partTelemetry || Object.keys(partTelemetry).length === 0) return null;

    const partTelemetryMap = parsePartTelemetryMap(partTelemetry);
    if (partTelemetryMap.size === 0) return null;

    const reasoningPartIds = extractPartIds(message.parts, "reasoning");
    const textPartIds = extractPartIds(message.parts, "text");
    const answerDurationMs = computeAnswerDurationMs(partTelemetryMap, textPartIds);
    const reasoningTotalMs = computeReasoningTotalMs(partTelemetryMap, reasoningPartIds);
    const transition = transitionTelemetry?.find((t) => t.kind === "reasoning_to_answer") ?? null;

    return { answerDurationMs, reasoningTotalMs, transitionAt: transition?.at ?? null };
  }, [message.generation_telemetry?.part_telemetry, message.generation_telemetry?.transition_telemetry, message.parts]);

  return (
    <>
      <div className="text-[10px] font-semibold text-muted-foreground uppercase tracking-wider mb-1 pt-2 border-t border-border">
        {t("chat.messageDetails.performance")}
      </div>
      <div className="space-y-2 text-xs">
        <div>
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            {t("chat.messageDetails.groupTotal")}
          </div>
          <div className="space-y-1 pl-3">
            <div>
              <span className="font-medium text-foreground">TTFT:</span>{" "}
              <span className="text-muted-foreground">
                {message.generation_telemetry?.time_to_first_token_ms !== undefined &&
                message.generation_telemetry?.time_to_first_token_ms !== null
                  ? `${message.generation_telemetry.time_to_first_token_ms}ms`
                  : "-"}
              </span>
            </div>

            <div>
              <span className="font-medium text-foreground">Generation Time:</span>{" "}
              <span className="text-muted-foreground">
                {generationDurationMs !== null ? `${(generationDurationMs / 1000).toFixed(2)}s` : "-"}
              </span>
            </div>

            <div>
              <span className="font-medium text-foreground">Speed:</span>{" "}
              <span className="text-muted-foreground">
                {tokensPerSecond !== null ? `${tokensPerSecond} tokens/s` : "-"}
              </span>
            </div>
          </div>
        </div>

        <div>
          <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            {t("chat.messageDetails.groupTimestamps")}
          </div>
          <div className="space-y-1 pl-3">
            <div>
              <span className="font-medium text-foreground">{t("chat.messageDetails.generationStartedAt")}:</span>{" "}
              <span className="text-muted-foreground">
                {message.generation_telemetry?.started_at
                  ? formatDisplay(message.generation_telemetry.started_at)
                  : "-"}
              </span>
            </div>

            <div>
              <span className="font-medium text-foreground">{t("chat.messageDetails.generationCompletedAt")}:</span>{" "}
              <span className="text-muted-foreground">
                {message.generation_telemetry?.completed_at
                  ? formatDisplay(message.generation_telemetry.completed_at)
                  : "-"}
              </span>
            </div>
          </div>
        </div>

        {partMetrics && (
          <div>
            <div className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              {t("chat.messageDetails.groupParts")}
            </div>
            <div className="space-y-1 pl-3">
              <div>
                <span className="font-medium text-foreground">{t("chat.messageDetails.answerGenerationTime")}:</span>{" "}
                <span className="text-muted-foreground">
                  {partMetrics.answerDurationMs !== null ? `${(partMetrics.answerDurationMs / 1000).toFixed(2)}s` : "-"}
                </span>
              </div>
              {partMetrics.reasoningTotalMs !== null && (
                <div>
                  <span className="font-medium text-foreground">
                    {t("chat.messageDetails.reasoningGenerationTime")}:
                  </span>{" "}
                  <span className="text-muted-foreground">
                    {`${(partMetrics.reasoningTotalMs / 1000).toFixed(2)}s`}
                  </span>
                </div>
              )}
              {partMetrics.transitionAt !== null && (
                <div>
                  <span className="font-medium text-foreground">
                    {t("chat.messageDetails.reasoningToAnswerSwitchTime")}:
                  </span>{" "}
                  <span className="text-muted-foreground">{formatDisplay(partMetrics.transitionAt)}</span>
                </div>
              )}
            </div>
          </div>
        )}
      </div>
    </>
  );
};

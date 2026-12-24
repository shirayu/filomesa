import { useTranslation } from "react-i18next";
import type { VisualCategory } from "@/constants/visual-categories";
import { useNowMs } from "@/hooks/useNowMs";
import type { ProviderRuntimeStatusResponse } from "@/types/api/types.gen";
import type { TranslationFunction } from "@/types/translation";
import { ProviderRuntimeStatusDetail } from "./ProviderRuntimeStatusDetail";
import {
  formatBytesLike,
  formatDateTime,
  formatRatioPercent,
  formatRelativeTime,
} from "./providerRuntimeStatusFormatting";

export type ProviderRuntimeStatusQuery = {
  data: ProviderRuntimeStatusResponse | undefined;
  isLoading: boolean;
  error: unknown;
};

type ProviderRuntimeStatusSummaryProps = {
  status: ProviderRuntimeStatusQuery;
  t: TranslationFunction;
  hideUnsupported?: boolean;
  variant?: "compact" | "detail";
  showSampleTime?: boolean;
  nowMs?: number;
  category?: VisualCategory;
};

type SampledTimeProps = {
  sampledAt: NonNullable<NonNullable<ProviderRuntimeStatusQuery["data"]>["performance"]>["sampled_at"];
  nowMs: number | undefined;
  t: TranslationFunction;
};

/** When the status was sampled, relative to `nowMs` or else to a ticking clock. */
const SampledTime = ({ sampledAt, nowMs, t }: SampledTimeProps) => {
  const { i18n } = useTranslation();
  const tickingNowMs = useNowMs();
  return (
    <span className="text-muted-foreground text-xs">
      {t("providers.runtimeStatus.sampledTime", {
        time: formatDateTime(sampledAt),
        relativeTime: formatRelativeTime(
          sampledAt,
          nowMs ?? tickingNowMs,
          i18n.resolvedLanguage ?? i18n.language ?? "en",
        ),
      })}
    </span>
  );
};

export const ProviderRuntimeStatusSummary = ({
  status,
  t,
  hideUnsupported = false,
  variant = "compact",
  showSampleTime = false,
  nowMs,
  category,
}: ProviderRuntimeStatusSummaryProps) => {
  const { data, isLoading, error } = status;
  if (isLoading) {
    return <span className="text-muted-foreground text-sm">{t("providers.runtimeStatus.loading")}</span>;
  }

  if (error || !data) {
    return <span className="text-muted-foreground text-sm">{t("providers.runtimeStatus.error")}</span>;
  }

  if (!data.supported) {
    if (hideUnsupported) return null;
    return <span className="text-muted-foreground text-sm">{t("providers.runtimeStatus.unsupported")}</span>;
  }

  if (!data.performance) {
    return <span className="text-muted-foreground text-sm">{t("providers.runtimeStatus.unavailable")}</span>;
  }

  if (variant === "detail") {
    return <ProviderRuntimeStatusDetail data={data} t={t} category={category} />;
  }

  if (data.performance.gpus.length === 0) {
    return (
      <span className="text-muted-foreground text-sm">
        {data.performance.gpu_monitoring_waiting_for_model
          ? t("providers.runtimeStatus.gpuWaitingForModel")
          : t("providers.runtimeStatus.noGpuStats")}
      </span>
    );
  }

  const sampledAt = data.performance.sampled_at;

  return (
    <span className="inline-flex flex-col gap-0.5 text-sm">
      {data.performance.gpus.map((gpu) => (
        <span key={gpu.gpu_id} title={gpu.name}>
          {t("providers.runtimeStatus.vramUsage", {
            usedSize: formatBytesLike(gpu.vram_used_size_bytes, gpu.vram_total_size_bytes),
            totalSize: formatBytesLike(gpu.vram_total_size_bytes, gpu.vram_total_size_bytes),
            percent: formatRatioPercent(gpu.vram_used_size_bytes, gpu.vram_total_size_bytes),
          })}
        </span>
      ))}
      {showSampleTime && <SampledTime sampledAt={sampledAt} nowMs={nowMs} t={t} />}
    </span>
  );
};

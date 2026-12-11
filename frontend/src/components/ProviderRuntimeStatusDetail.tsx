import { PageDetailTable, PageDetailTableRow, SectionHeading } from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import type { VisualCategory } from "@/constants/visual-categories";
import type { ProviderRuntimeStatusResponse } from "@/types/api/types.gen";
import type { TranslationFunction } from "@/types/translation";
import { formatBytes } from "@/utils/formatBytes";
import {
  formatBytesLike,
  formatNumber,
  formatOptionalPercent,
  formatOptionalTemperature,
  formatPercent,
  formatRatioPercent,
} from "./providerRuntimeStatusFormatting";

interface ProviderRuntimeStatusDetailProps {
  data: ProviderRuntimeStatusResponse;
  t: TranslationFunction;
  category?: VisualCategory;
}

export const ProviderRuntimeStatusDetail = ({ data, t, category }: ProviderRuntimeStatusDetailProps) => {
  const performance = data.performance;
  if (!performance) return null;

  const system = performance.system;
  const cpuSummary = system ? summarizePercentValues(system.cpu_utilization_percent_per_core) : null;

  return (
    <div className={SURFACE_LAYOUT.detailGroup.root}>
      {system && (
        <section className={SURFACE_LAYOUT.detailGroup.group}>
          <SectionHeading level="h3" category={category}>
            {t("providers.runtimeStatus.system")}
          </SectionHeading>
          <PageDetailTable label={t("providers.runtimeStatus.system")}>
            <RuntimeMetric
              label={t("providers.runtimeStatus.cpu")}
              value={cpuSummary ? formatPercent(cpuSummary.average) : "-"}
            />
            <RuntimeMetric
              label={t("providers.runtimeStatus.cpuCores")}
              value={
                cpuSummary
                  ? t("providers.runtimeStatus.cpuCoresSummary", {
                      count: cpuSummary.count,
                      minPercent: formatPercent(cpuSummary.min),
                      maxPercent: formatPercent(cpuSummary.max),
                    })
                  : "-"
              }
            />
            <RuntimeMetric
              label={t("providers.runtimeStatus.ram")}
              value={t("providers.runtimeStatus.vramUsage", {
                usedSize: formatBytesLike(system.ram_used_size_bytes, system.ram_total_size_bytes),
                totalSize: formatBytesLike(system.ram_total_size_bytes, system.ram_total_size_bytes),
                percent: formatRatioPercent(system.ram_used_size_bytes, system.ram_total_size_bytes),
              })}
            />
            <RuntimeMetric
              label={t("providers.runtimeStatus.ramFree")}
              value={formatBytes(system.ram_free_size_bytes)}
            />
            <RuntimeMetric
              label={t("providers.runtimeStatus.swap")}
              value={t("providers.runtimeStatus.vramUsage", {
                usedSize: formatBytesLike(system.swap_used_size_bytes, system.swap_total_size_bytes),
                totalSize: formatBytesLike(system.swap_total_size_bytes, system.swap_total_size_bytes),
                percent: formatRatioPercent(system.swap_used_size_bytes, system.swap_total_size_bytes),
              })}
            />
            <RuntimeMetric
              label={t("providers.runtimeStatus.loadAverage")}
              value={[system.load_average_1m, system.load_average_5m, system.load_average_15m]
                .map(formatNumber)
                .join(" / ")}
            />
          </PageDetailTable>
          {system.network_io.length > 0 && <NetworkMetrics data={system.network_io} t={t} />}
        </section>
      )}

      <section className={SURFACE_LAYOUT.detailGroup.group}>
        <SectionHeading level="h3" category={category}>
          {t("providers.runtimeStatus.gpus")}
        </SectionHeading>
        {performance.gpus.length === 0 && (
          <span className="text-muted-foreground text-xs">
            {performance.gpu_monitoring_waiting_for_model
              ? t("providers.runtimeStatus.gpuWaitingForModel")
              : t("providers.runtimeStatus.noGpuStats")}
          </span>
        )}
        {performance.gpus.map((gpu) => (
          <div key={gpu.gpu_id} className={SURFACE_LAYOUT.detailGroup.item}>
            <SectionHeading
              level="h4"
              details={{
                titleAttr: gpu.name,
                suffix: <span className="text-muted-foreground text-xs">{gpu.gpu_id}</span>,
              }}
            >
              {gpu.name}
            </SectionHeading>
            <PageDetailTable label={gpu.name}>
              <RuntimeMetric
                label={t("providers.runtimeStatus.vram")}
                value={t("providers.runtimeStatus.vramUsage", {
                  usedSize: formatBytesLike(gpu.vram_used_size_bytes, gpu.vram_total_size_bytes),
                  totalSize: formatBytesLike(gpu.vram_total_size_bytes, gpu.vram_total_size_bytes),
                  percent: formatRatioPercent(gpu.vram_used_size_bytes, gpu.vram_total_size_bytes),
                })}
              />
              <RuntimeMetric
                label={t("providers.runtimeStatus.gpuUtilization")}
                value={formatOptionalPercent(gpu.gpu_utilization_percent)}
              />
              <RuntimeMetric
                label={t("providers.runtimeStatus.temperature")}
                value={formatOptionalTemperature(gpu.temperature_celsius)}
              />
              <RuntimeMetric
                label={t("providers.runtimeStatus.vramTemperature")}
                value={formatOptionalTemperature(gpu.vram_temperature_celsius)}
              />
              <RuntimeMetric
                label={t("providers.runtimeStatus.fanSpeed")}
                value={formatOptionalPercent(gpu.fan_speed_percent)}
              />
              <RuntimeMetric
                label={t("providers.runtimeStatus.powerDraw")}
                value={
                  gpu.power_draw_watts === null || gpu.power_draw_watts === undefined
                    ? "-"
                    : `${formatNumber(gpu.power_draw_watts)} W`
                }
              />
            </PageDetailTable>
          </div>
        ))}
      </section>
    </div>
  );
};

type NetworkIo = NonNullable<NonNullable<ProviderRuntimeStatusResponse["performance"]>["system"]>["network_io"];

const NetworkMetrics = ({ data, t }: { data: NetworkIo; t: ProviderRuntimeStatusDetailProps["t"] }) => (
  <section className={SURFACE_LAYOUT.detailGroup.group}>
    <SectionHeading level="h4">{t("providers.runtimeStatus.network")}</SectionHeading>
    <PageDetailTable label={t("providers.runtimeStatus.network")}>
      {data.map((net) => {
        const referenceBytes = Math.max(net.received_size_bytes, net.sent_size_bytes);
        return (
          <RuntimeMetric
            key={net.name}
            label={net.name}
            value={t("providers.runtimeStatus.networkBytes", {
              received: formatBytesLike(net.received_size_bytes, referenceBytes),
              sent: formatBytesLike(net.sent_size_bytes, referenceBytes),
            })}
          />
        );
      })}
    </PageDetailTable>
  </section>
);

interface RuntimeMetricProps {
  label: string;
  value: string;
}

const RuntimeMetric = ({ label, value }: RuntimeMetricProps) => <PageDetailTableRow label={label} value={value} />;

interface PercentSummary {
  average: number;
  count: number;
  max: number;
  min: number;
}

const summarizePercentValues = (values: number[]): PercentSummary | null => {
  if (values.length === 0) return null;
  return {
    average: values.reduce((sum, value) => sum + value, 0) / values.length,
    count: values.length,
    max: Math.max(...values),
    min: Math.min(...values),
  };
};

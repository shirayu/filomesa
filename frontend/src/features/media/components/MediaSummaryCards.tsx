import { AlertCircle, CheckCircle2, HardDrive, Library } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { MediaListSummary } from "@/types/api/types.gen";
import { formatBytes } from "@/utils/formatBytes";

interface MediaSummaryCardsProps {
  summary: MediaListSummary | undefined;
}

export function MediaSummaryCards({ summary }: MediaSummaryCardsProps) {
  const { t } = useTranslation();
  if (!summary) return null;

  // Calculate optimization savings
  const savedBytes = Math.max(0, summary.total_source_size_bytes - summary.total_stored_size_bytes);
  const savePercent =
    summary.total_source_size_bytes > 0 ? Math.round((savedBytes / summary.total_source_size_bytes) * 100) : 0;

  const cards = [
    {
      label: t("media.summary.assetsTotal"),
      value: summary.in_use_count + summary.unreferenced_count + summary.temporary_count,
      detail: `${t("media.summary.purposeDetail", {
        vision: summary.vision_count,
        audio: summary.audio_count,
        document: summary.document_count,
      })} · ${t("media.summary.temporaryDetail", { count: summary.temporary_count })}`,
      icon: Library,
    },
    {
      label: t("media.summary.inUse"),
      value: summary.in_use_count,
      detail: t("media.summary.protectedDetail"),
      icon: CheckCircle2,
    },
    {
      label: t("media.summary.unreferenced"),
      value: summary.unreferenced_count,
      detail: t("media.summary.deletableDetail"),
      icon: AlertCircle,
    },
    {
      label: t("media.summary.storageUsed"),
      value: formatBytes(summary.total_stored_size_bytes),
      detail: t("media.summary.savedDetail", { size: formatBytes(savedBytes), percent: savePercent }),
      icon: HardDrive,
    },
  ];

  return (
    <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
      {cards.map((card) => (
        <Card key={card.label}>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 p-4 pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">{card.label}</CardTitle>
            <card.icon className="size-4 text-muted-foreground" />
          </CardHeader>
          <CardContent className="p-4 pt-0">
            <p className="text-2xl font-semibold">{card.value}</p>
            <p className="mt-1 text-xs text-muted-foreground">{card.detail}</p>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

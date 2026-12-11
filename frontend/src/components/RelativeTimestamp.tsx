import { useTranslation } from "react-i18next";
import { formatDateTime, formatRelativeTime } from "@/components/providerRuntimeStatusFormatting";
import { useNowMs } from "@/hooks/useNowMs";

interface RelativeTimestampProps {
  value: string | null | undefined;
  emptyLabel: string;
  className?: string;
  formatTime?: (value: string) => string;
}

export const RelativeTimestamp = ({ value, emptyLabel, className, formatTime }: RelativeTimestampProps) => {
  const { t, i18n } = useTranslation();
  const nowMs = useNowMs();

  if (!value) {
    return <span className={className}>{emptyLabel}</span>;
  }

  const locale = i18n.resolvedLanguage ?? i18n.language ?? "en";

  return (
    <span className={className}>
      {t("common.time.timeWithRelative", {
        time: formatTime ? formatTime(value) : formatDateTime(value),
        relativeTime: formatRelativeTime(value, nowMs, locale),
      })}
    </span>
  );
};

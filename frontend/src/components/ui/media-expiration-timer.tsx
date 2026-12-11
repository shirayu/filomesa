import { useTranslation } from "react-i18next";
import { Countdown } from "@/components/ui/countdown";
import { MS_PER_SECOND } from "@/constants/time";

interface MediaExpirationTimerProps {
  expiresAt: string;
  className?: string;
}

export function MediaExpirationTimer({ expiresAt, className }: MediaExpirationTimerProps) {
  const { t } = useTranslation();
  const expirationTimestamp = Math.floor(new Date(expiresAt).getTime() / MS_PER_SECOND);
  const isExpired = expirationTimestamp <= Math.floor(Date.now() / MS_PER_SECOND);

  if (isExpired) {
    return <span className={className}>{t("media.expiration.expired")}</span>;
  }

  return (
    <span className={className} title={new Date(expiresAt).toLocaleString()}>
      <Countdown expirationTimestamp={expirationTimestamp} />
    </span>
  );
}

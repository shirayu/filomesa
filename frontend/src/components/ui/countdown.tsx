import { MS_PER_SECOND, SECONDS_PER_HOUR, SECONDS_PER_MINUTE } from "@/constants/time";
import { SECOND_TICK_INTERVAL_MS } from "@/constants/ui";
import { useNowMs } from "@/hooks/useNowMs";

interface CountdownProps {
  expirationTimestamp: number;
}

export function Countdown({ expirationTimestamp }: CountdownProps) {
  const nowMs = useNowMs(SECOND_TICK_INTERVAL_MS);
  const timeRemaining = Math.max(expirationTimestamp - Math.floor(nowMs / MS_PER_SECOND), 0);

  const formatTimeRemaining = (seconds: number) => {
    const hours = Math.floor(seconds / SECONDS_PER_HOUR);
    const minutes = Math.floor((seconds % SECONDS_PER_HOUR) / SECONDS_PER_MINUTE);
    const secs = seconds % SECONDS_PER_MINUTE;
    return `${hours.toString().padStart(2, "0")}:${minutes.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}`;
  };

  return <span>{timeRemaining > 0 ? formatTimeRemaining(timeRemaining) : "Expired"}</span>;
}

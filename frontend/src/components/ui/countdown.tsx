import { useEffect, useState } from "react";
import { MS_PER_SECOND, SECONDS_PER_HOUR, SECONDS_PER_MINUTE } from "@/constants/time";
import { SECOND_TICK_INTERVAL_MS } from "@/constants/ui";

interface CountdownProps {
  expirationTimestamp: number;
}

export function Countdown({ expirationTimestamp }: CountdownProps) {
  const [timeRemaining, setTimeRemaining] = useState<number | null>(null);

  useEffect(() => {
    const updateTimer = () => {
      const now = Math.floor(Date.now() / MS_PER_SECOND);
      const remaining = expirationTimestamp - now;
      setTimeRemaining(Math.max(remaining, 0));
    };

    // Reset timer when expirationTimestamp changes
    setTimeRemaining(null);
    updateTimer();
    const interval = setInterval(updateTimer, SECOND_TICK_INTERVAL_MS);

    return () => clearInterval(interval);
  }, [expirationTimestamp]);

  const formatTimeRemaining = (seconds: number) => {
    const hours = Math.floor(seconds / SECONDS_PER_HOUR);
    const minutes = Math.floor((seconds % SECONDS_PER_HOUR) / SECONDS_PER_MINUTE);
    const secs = seconds % SECONDS_PER_MINUTE;
    return `${hours.toString().padStart(2, "0")}:${minutes.toString().padStart(2, "0")}:${secs.toString().padStart(2, "0")}`;
  };

  if (timeRemaining === null) return null;

  return <span>{timeRemaining > 0 ? formatTimeRemaining(timeRemaining) : "Expired"}</span>;
}

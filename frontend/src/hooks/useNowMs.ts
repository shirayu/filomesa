import { useEffect, useState } from "react";

const DEFAULT_TICK_MS = 1_000;

export const useNowMs = (tickMs: number = DEFAULT_TICK_MS): number => {
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    const intervalHandle = window.setInterval(() => setNowMs(Date.now()), tickMs);
    return () => window.clearInterval(intervalHandle);
  }, [tickMs]);

  return nowMs;
};

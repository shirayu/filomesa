import { MS_PER_SECOND, SECONDS_PER_MINUTE } from "@/constants/time";
import type { DurationMilliseconds } from "@/types/semantic-types.gen";

export const formatElapsed = (elapsedMs: DurationMilliseconds): string => {
  const totalSeconds = Math.floor(elapsedMs / MS_PER_SECOND);
  const minutes = Math.floor(totalSeconds / SECONDS_PER_MINUTE);
  const seconds = totalSeconds % SECONDS_PER_MINUTE;
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}`;
};

export const formatSeconds = (elapsedMs: DurationMilliseconds): string => `${(elapsedMs / MS_PER_SECOND).toFixed(2)}s`;

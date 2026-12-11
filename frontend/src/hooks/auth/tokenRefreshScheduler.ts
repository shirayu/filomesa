import { MS_PER_MINUTE, MS_PER_SECOND } from "@/constants/time";
import {
  type DurationMilliseconds,
  type DurationSeconds,
  trustedDurationMilliseconds,
  trustedDurationSeconds,
} from "@/types/semantic-types.gen";

const REFRESH_RETRY_DELAYS_MS = [
  trustedDurationMilliseconds(10 * MS_PER_SECOND),
  trustedDurationMilliseconds(30 * MS_PER_SECOND),
  trustedDurationMilliseconds(MS_PER_MINUTE),
] as const satisfies readonly DurationMilliseconds[];
export const MAX_CSRF_MISSING_RETRIES = 3;

export const getSecondsUntil = (expiresAt?: string | null): DurationSeconds | null => {
  if (!expiresAt) {
    return null;
  }

  const expiresAtMs = Date.parse(expiresAt);
  if (Number.isNaN(expiresAtMs)) {
    return null;
  }

  return trustedDurationSeconds(Math.max(0, Math.floor((expiresAtMs - Date.now()) / MS_PER_SECOND)));
};

export const getRefreshRetryDelay = (retryCount: number): DurationMilliseconds =>
  REFRESH_RETRY_DELAYS_MS[Math.min(retryCount - 1, REFRESH_RETRY_DELAYS_MS.length - 1)];

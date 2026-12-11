import { type DurationMilliseconds, trustedDurationMilliseconds } from "@/types/semantic-types.gen";

export const REFRESH_LOCK_FALLBACK_BACKOFF_MIN_MS = trustedDurationMilliseconds(50);
export const REFRESH_LOCK_FALLBACK_BACKOFF_MAX_MS = trustedDurationMilliseconds(250);

export const getRefreshLockFallbackBackoffMs = (): DurationMilliseconds => {
  const range = Number(REFRESH_LOCK_FALLBACK_BACKOFF_MAX_MS) - Number(REFRESH_LOCK_FALLBACK_BACKOFF_MIN_MS) + 1;
  return trustedDurationMilliseconds(Number(REFRESH_LOCK_FALLBACK_BACKOFF_MIN_MS) + Math.floor(Math.random() * range));
};

export const waitForRefreshLockFallbackBackoff = (
  delayMs: DurationMilliseconds,
  signal: AbortSignal,
): Promise<boolean> =>
  new Promise((resolve) => {
    if (signal.aborted) {
      resolve(false);
      return;
    }

    let timeoutId: ReturnType<typeof setTimeout> | null = null;
    const handleAbort = (): void => {
      if (timeoutId !== null) {
        clearTimeout(timeoutId);
        timeoutId = null;
      }
      signal.removeEventListener("abort", handleAbort);
      resolve(false);
    };

    timeoutId = setTimeout(() => {
      timeoutId = null;
      signal.removeEventListener("abort", handleAbort);
      resolve(true);
    }, delayMs);
    signal.addEventListener("abort", handleAbort, { once: true });
  });

import { NORMAL_APP_READINESS_MAX_ATTEMPTS, NORMAL_APP_READINESS_POLL_INTERVAL_MS } from "@/constants/ui";
import { apiClient } from "@/lib/api-client";
import { getReadyReadyGet } from "@/types/api/sdk.gen";

export type ReadinessResult = "ready" | "timeout";

export interface ReadinessPollingOptions {
  readonly maxAttempts?: number;
  readonly intervalMs?: number;
  readonly signal?: AbortSignal;
  readonly sleep?: (milliseconds: number, signal?: AbortSignal) => Promise<void>;
}

const sleep = (milliseconds: number, signal?: AbortSignal): Promise<void> =>
  new Promise((resolve, reject) => {
    const timeout = window.setTimeout(resolve, milliseconds);
    signal?.addEventListener(
      "abort",
      () => {
        window.clearTimeout(timeout);
        reject(signal.reason ?? new DOMException("The readiness poll was aborted.", "AbortError"));
      },
      { once: true },
    );
  });

export const pollNormalAppReadiness = async ({
  maxAttempts = NORMAL_APP_READINESS_MAX_ATTEMPTS,
  intervalMs = NORMAL_APP_READINESS_POLL_INTERVAL_MS,
  signal,
  sleep: sleepFn = sleep,
}: ReadinessPollingOptions = {}): Promise<ReadinessResult> => {
  for (let attempt = 0; attempt < maxAttempts; attempt += 1) {
    if (signal?.aborted) {
      return "timeout";
    }

    try {
      const response = await getReadyReadyGet({ client: apiClient, signal });
      if (response.data?.status === "ready") {
        return "ready";
      }
    } catch {
      // The setup process can briefly lose its port while the normal app starts.
    }

    if (attempt < maxAttempts - 1) {
      try {
        await sleepFn(intervalMs * 2 ** Math.min(attempt, 4), signal);
      } catch {
        return "timeout";
      }
    }
  }
  return "timeout";
};

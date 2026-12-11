import type { RunningModelsFrame } from "./runningModelsFrame";
import { consumeStream, isAbortError } from "./runningModelsStream";

const RUNNING_MODELS_STREAM_URL = `${import.meta.env.VITE_FILOMESA_API_URL || ""}/api/models/running/stream`;
const RECONNECT_DELAY_MS = 3000;
const CAPABILITY_PROBE_DELAY_MS = 60_000;

/** Receives what one running-models stream produces; shared by the worker hub and the per-tab fallback. */
export type RunningModelsSink = {
  onFrame: (frame: RunningModelsFrame) => void;
  /** The backend answered 204: SSE is not supported, so there is nothing running. */
  onUnsupported: () => void;
};

export type RunningModelsConnection = {
  /** Drop the current request and the pending retry, then connect again right away. */
  wake: () => void;
  /** Whether a request is open (connecting or streaming); false while waiting to retry or probe. */
  hasActiveRequest: () => boolean;
  /** Abort the request, cancel the retry, and ignore anything a stale request still delivers. */
  close: () => void;
};

export type OpenRunningModelsConnection = (sink: RunningModelsSink) => RunningModelsConnection;

/**
 * Owns exactly one running-models SSE stream with its retry policy (3s after a failure, a 60s capability probe after
 * a 204). Generation numbers make a request that finishes after `wake` or `close` inert.
 */
export const openRunningModelsConnection: OpenRunningModelsConnection = (sink) => {
  let closed = false;
  let retryTimer: ReturnType<typeof setTimeout> | null = null;
  let activeController: AbortController | null = null;
  let requestGeneration = 0;
  let wakeQueued = false;

  const clearRetryTimer = () => {
    if (retryTimer !== null) {
      clearTimeout(retryTimer);
      retryTimer = null;
    }
  };

  const schedule = (delayMs: number) => {
    if (closed) return;
    clearRetryTimer();
    // lint: singleton-effect-exempt - the running-models connection owns its retry timer
    retryTimer = setTimeout(() => {
      retryTimer = null;
      start();
    }, delayMs);
  };

  const isCurrentRequest = (controller: AbortController, generation: number) =>
    !closed && activeController === controller && generation === requestGeneration;

  const handleResponse = async (response: Response, controller: AbortController, generation: number) => {
    if (!isCurrentRequest(controller, generation)) return;
    if (response.status === 204) {
      activeController = null;
      requestGeneration += 1;
      sink.onUnsupported();
      schedule(CAPABILITY_PROBE_DELAY_MS);
      return;
    }
    if (!response.ok || !response.body) {
      activeController = null;
      schedule(RECONNECT_DELAY_MS);
      return;
    }
    await consumeStream(response.body, (frame) => {
      if (isCurrentRequest(controller, generation)) sink.onFrame(frame);
    });
    if (!isCurrentRequest(controller, generation)) return;
    activeController = null;
    schedule(RECONNECT_DELAY_MS);
  };

  const handleRequestError = (err: unknown, controller: AbortController, generation: number) => {
    if (!isCurrentRequest(controller, generation)) return;
    activeController = null;
    if (controller.signal.aborted || isAbortError(err)) return;
    console.error("Running models SSE error:", err);
    schedule(RECONNECT_DELAY_MS);
  };

  const runRequest = async (controller: AbortController, generation: number) => {
    try {
      // lint: singleton-effect-exempt - the running-models connection is the single owner of this SSE request
      // lint: raw-api-call-exempt - running-models SSE requires direct ReadableStream consumption
      const response = await fetch(RUNNING_MODELS_STREAM_URL, {
        credentials: "include",
        signal: controller.signal,
        headers: { Accept: "text/event-stream" },
      });
      await handleResponse(response, controller, generation);
    } catch (err) {
      handleRequestError(err, controller, generation);
    }
  };

  const start = () => {
    if (closed || activeController !== null) return;
    const controller = new AbortController();
    const generation = ++requestGeneration;
    activeController = controller;
    void runRequest(controller, generation);
  };

  start();

  return {
    hasActiveRequest: () => activeController !== null,
    wake: () => {
      if (closed) return;
      clearRetryTimer();
      // Wake requests arriving in the same turn (several tabs, or focus plus visibilitychange) reconnect once.
      if (wakeQueued) return;
      wakeQueued = true;
      queueMicrotask(() => {
        wakeQueued = false;
        if (closed) return;
        if (activeController !== null) {
          requestGeneration += 1;
          activeController.abort();
          activeController = null;
        }
        start();
      });
    },
    close: () => {
      closed = true;
      requestGeneration += 1;
      clearRetryTimer();
      activeController?.abort();
      activeController = null;
    },
  };
};

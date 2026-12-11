import {
  openRunningModelsConnection,
  type RunningModelsConnection,
  type RunningModelsSink,
} from "./runningModelsConnection";
import {
  RUNNING_MODELS_PORT_CLOSE,
  RUNNING_MODELS_PORT_RECONNECT,
  type RunningModelsPortMessage,
  type RunningModelsPortRequest,
} from "./runningModelsHub";

/** What a tab holds of the origin's shared worker: its port, and the worker's own load failure. */
export type RunningModelsWorker = {
  port: {
    postMessage: (message: RunningModelsPortRequest) => void;
    onmessage: ((event: MessageEvent<RunningModelsPortMessage>) => void) | null;
    close: () => void;
  };
  onerror: ((event: ErrorEvent) => void) | null;
};

const WORKER_NAME = "filomesa-running-models";

// A browser without `SharedWorker`, or one that refuses to start it, leaves the tab to hold its own stream.
function openSharedWorker(): RunningModelsWorker | null {
  if (typeof SharedWorker === "undefined") return null;
  try {
    return new SharedWorker(new URL("./runningModels.worker.ts", import.meta.url), {
      type: "module",
      name: WORKER_NAME,
    });
  } catch {
    return null;
  }
}

/**
 * Receives running-models frames while the origin as a whole holds one stream: the shared worker opens it and relays
 * frames. Only when the worker cannot be created, or fails to load before saying anything, does this tab open its own
 * stream. A transient network failure never degrades here: the worker retries and the tab keeps no request open.
 */
export function subscribeRunningModels(
  sink: RunningModelsSink,
  openWorker: () => RunningModelsWorker | null = openSharedWorker,
  openOwn: (sink: RunningModelsSink) => RunningModelsConnection = openRunningModelsConnection,
): RunningModelsConnection {
  let worker = openWorker();
  if (worker === null) return openOwn(sink);

  let own: RunningModelsConnection | null = null;
  let closed = false;

  const attach = (target: RunningModelsWorker) => {
    let heardWorker = false;
    target.port.onmessage = (event) => {
      if (closed || own !== null || worker !== target) return;
      heardWorker = true;
      const message = event.data;
      if (message.type === "frame") sink.onFrame(message.frame);
      else if (message.type === "unsupported") sink.onUnsupported();
    };
    target.onerror = () => {
      if (closed || own !== null || heardWorker || worker !== target) return;
      target.port.close();
      worker = null;
      own = openOwn(sink);
    };
  };

  // A page that is going away (tab close, reload, navigation) cannot be relied on to run effect cleanup, and a port
  // the worker still counts would keep the stream and the retained frame alive after the last real subscriber leaves.
  const releaseWorker = () => {
    if (own !== null || worker === null) return;
    const leaving = worker;
    worker = null;
    leaving.port.postMessage(RUNNING_MODELS_PORT_CLOSE);
    leaving.port.close();
  };
  const leaveWorker = () => {
    if (!closed) releaseWorker();
  };
  // A page restored from the back/forward cache has no port any more: join again as a new tab.
  const rejoinWorker = (event: PageTransitionEvent) => {
    if (!event.persisted || closed || own !== null || worker !== null) return;
    worker = openWorker();
    if (worker === null) own = openOwn(sink);
    else attach(worker);
  };
  // lint: singleton-effect-exempt - the running-models client owns its page lifecycle listeners.
  window.addEventListener("pagehide", leaveWorker);
  // lint: singleton-effect-exempt - the running-models client owns its page lifecycle listeners.
  window.addEventListener("pageshow", rejoinWorker);

  attach(worker);
  return {
    hasActiveRequest: () => own?.hasActiveRequest() ?? false,
    wake: () => {
      if (own !== null) own.wake();
      else if (!closed) worker?.port.postMessage(RUNNING_MODELS_PORT_RECONNECT);
    },
    close: () => {
      closed = true;
      window.removeEventListener("pagehide", leaveWorker);
      window.removeEventListener("pageshow", rejoinWorker);
      own?.close();
      releaseWorker();
    },
  };
}

import type { RunningModelsWorker } from "./runningModelsClient";
import { openRunningModelsConnection } from "./runningModelsConnection";
import { createRunningModelsHub, type RunningModelsHubPort } from "./runningModelsHub";

/** One in-process shared worker: the real hub and connection, with only the port transport simulated. */
export function createFakeSharedWorkerHost(nowMs?: () => number) {
  const hub = createRunningModelsHub(openRunningModelsConnection, nowMs);
  let attached = 0;
  return {
    get attachedCount() {
      return attached;
    },
    /** Same shape as `new SharedWorker(...)`: a port whose messages are structured-cloned like the real thing. */
    open: (): RunningModelsWorker => {
      attached += 1;
      const tabPort: RunningModelsWorker["port"] = {
        onmessage: null,
        postMessage: (message) => {
          hubPort.onmessage?.(new MessageEvent("message", { data: message }));
        },
        close: () => undefined,
      };
      const hubPort: RunningModelsHubPort = {
        onmessage: null,
        postMessage: (message) => {
          const data = structuredClone(message);
          // A real port queues until the receiver sets `onmessage`.
          queueMicrotask(() => tabPort.onmessage?.(new MessageEvent("message", { data })));
        },
      };
      hub.attach(hubPort);
      return { port: tabPort, onerror: null };
    },
  };
}

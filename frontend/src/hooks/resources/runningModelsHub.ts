import { type DurationMilliseconds, trustedDurationMilliseconds, type WireModelId } from "@/types/semantic-types.gen";
import type {
  OpenRunningModelsConnection,
  RunningModelsConnection,
  RunningModelsSink,
} from "./runningModelsConnection";
import type { RunningModelsFrame } from "./runningModelsFrame";

// Worker to tab. `ready` is sent on attach so a tab can tell a live worker from one that failed to load.
export type RunningModelsPortMessage =
  | { type: "ready" }
  | { type: "frame"; frame: RunningModelsFrame }
  | { type: "unsupported" };

// Tab to worker: `close` means this tab is gone; `reconnect` asks for a fresh stream.
export const RUNNING_MODELS_PORT_CLOSE = "close";
export const RUNNING_MODELS_PORT_RECONNECT = "reconnect";
export type RunningModelsPortRequest = typeof RUNNING_MODELS_PORT_CLOSE | typeof RUNNING_MODELS_PORT_RECONNECT;

/** The worker's end of one tab's `MessagePort`. */
export type RunningModelsHubPort = {
  postMessage: (message: RunningModelsPortMessage) => void;
  onmessage: ((event: MessageEvent) => void) | null;
};

// Reconnect requests from tabs reaching the worker as separate tasks within this window share one open request, so an
// all-tabs wake (a settings change, a window restore) does not tear the new stream down once per tab.
const RECONNECT_COALESCE_MS = 1000;

export type RunningModelsHub = { attach: (port: RunningModelsHubPort) => void };

type RetainedFrame = { frame: RunningModelsFrame; receivedAtMs: number };

const addHeldTime = (
  reported: ReadonlyMap<WireModelId, DurationMilliseconds>,
  heldMs: number,
): Map<WireModelId, DurationMilliseconds> =>
  new Map([...reported].map(([modelId, ms]) => [modelId, trustedDurationMilliseconds(ms + heldMs)]));

/**
 * The shared worker's logic: open the single stream when the first tab attaches, close it when the last tab leaves,
 * and relay frames to every attached tab. It holds only the latest frame and the attached ports, nothing persistent.
 *
 * A tab that joins later gets the retained frame with `catalogRefreshRequired: true`, matching the backend contract
 * that a connection's first snapshot obliges the receiver to refetch the catalog; existing tabs are not disturbed.
 */
export function createRunningModelsHub(
  open: OpenRunningModelsConnection,
  nowMs: () => number = () => performance.now(),
): RunningModelsHub {
  const ports = new Set<RunningModelsHubPort>();
  let connection: RunningModelsConnection | null = null;
  let retained: RetainedFrame | null = null;
  let unsupported = false;
  let lastReconnectAtMs = Number.NEGATIVE_INFINITY;

  const release = (port: RunningModelsHubPort) => {
    ports.delete(port);
    if (ports.size > 0) return;
    connection?.close();
    connection = null;
    retained = null;
    unsupported = false;
    lastReconnectAtMs = Number.NEGATIVE_INFINITY;
  };

  const requestReconnect = () => {
    const at = nowMs();
    // Only an open request absorbs a nearby wake; one that already ended (204, error) must not hide a newer wake.
    // Only an open request absorbs a nearby wake; one that already ended (204, error) must not hide a newer wake.
    if (at - lastReconnectAtMs < RECONNECT_COALESCE_MS && connection?.hasActiveRequest() === true) return;
    lastReconnectAtMs = at;
    connection?.wake();
  };

  const send = (port: RunningModelsHubPort, message: RunningModelsPortMessage) => {
    try {
      port.postMessage(message);
    } catch {
      // A tab that vanished without saying so; the browser ends the worker once no tab is left.
      release(port);
    }
  };

  const broadcast = (message: RunningModelsPortMessage) => {
    for (const port of [...ports]) send(port, message);
  };

  const sink: RunningModelsSink = {
    onFrame: (frame) => {
      retained = { frame, receivedAtMs: nowMs() };
      unsupported = false;
      broadcast({ type: "frame", frame });
    },
    onUnsupported: () => {
      retained = null;
      unsupported = true;
      broadcast({ type: "unsupported" });
    },
  };

  const replay = (port: RunningModelsHubPort) => {
    if (unsupported) {
      send(port, { type: "unsupported" });
      return;
    }
    if (retained === null) return;
    const heldMs = Math.max(0, nowMs() - retained.receivedAtMs);
    send(port, {
      type: "frame",
      frame: {
        ...retained.frame,
        startupElapsedByModel: addHeldTime(retained.frame.startupElapsedByModel, heldMs),
        catalogRefreshRequired: true,
      },
    });
  };

  return {
    attach: (port) => {
      ports.add(port);
      port.onmessage = (event) => {
        if (event.data === RUNNING_MODELS_PORT_CLOSE) release(port);
        else if (event.data === RUNNING_MODELS_PORT_RECONNECT) requestReconnect();
      };
      send(port, { type: "ready" });
      if (!ports.has(port)) return;
      if (connection === null) connection = open(sink);
      else replay(port);
    },
  };
}

import path from "node:path";
import { fileURLToPath } from "node:url";
import { Worker } from "node:worker_threads";
import { describe, expect, it } from "vitest";

// This module's real BroadcastChannel transport is process-wide by design: any two
// instances that open the same channel name deliver to each other, including across
// worker_threads in the same process (Vitest's `pool: "threads"` runs test files this
// way). That is exactly the leak that traced through AuthProvider consuming this
// module's singleton directly instead of through crossTabEventBus's provider-scoped
// instance (see docs/cross-cutting/multi-tab.md for the bus-proxy consumption
// contract this enforces). This test fixes the transport-level fact as a regression:
// opening the same fixed channel name from two worker_threads delivers messages
// between them, so any future direct/reintroduced consumer of that fixed channel
// name would reproduce the leak this closed.
const workerScript = path.join(path.dirname(fileURLToPath(import.meta.url)), "crossTabEvents.workerThreads.worker.mjs");

const runWorker = (channelName: string, mode: "sender" | "receiver"): Promise<string[]> =>
  new Promise((resolve, reject) => {
    const messages: string[] = [];
    const worker = new Worker(workerScript, { workerData: { channelName, mode } });
    worker.on("message", (message: string) => {
      messages.push(message);
      if (message === "done") {
        void worker.terminate().then(() => resolve(messages));
      }
    });
    worker.on("error", reject);
  });

describe("BroadcastChannel across worker_threads", () => {
  it("delivers messages from one worker_thread to another on the same fixed channel name", async () => {
    const channelName = `z14-repro-${Date.now()}`;
    const receiverPromise = runWorker(channelName, "receiver");
    // Give the receiver a moment to attach its listener before the sender posts.
    await new Promise((resolve) => setTimeout(resolve, 50));
    const senderPromise = runWorker(channelName, "sender");

    const [receiverMessages] = await Promise.all([receiverPromise, senderPromise]);

    expect(receiverMessages).toContain("received:hello-from-sender");
  });
});

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { trustedWireModelId, type WireModelId } from "@/types/semantic-types.gen";
import { type RunningModelsWorker, subscribeRunningModels } from "./runningModelsClient";
import type { RunningModelsConnection, RunningModelsSink } from "./runningModelsConnection";
import type { RunningModelsFrame } from "./runningModelsFrame";
import { createFakeSharedWorkerHost } from "./runningModelsWorker.testUtils";

const encoder = new TextEncoder();

type OpenStream = {
  response: Response;
  push: (payload: string) => void;
  close: () => void;
  signal: AbortSignal | null | undefined;
};

function openStream(signal: AbortSignal | null | undefined): OpenStream {
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const body = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c;
    },
  });
  return {
    response: new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } }),
    push: (payload) => controller.enqueue(encoder.encode(`data: ${payload}\n\n`)),
    close: () => controller.close(),
    signal,
  };
}

const flush = async () => {
  await vi.advanceTimersByTimeAsync(0);
};

type Tab = { frames: RunningModelsFrame[]; unsupported: number; sink: RunningModelsSink };

const makeTab = (): Tab => {
  const tab: Tab = {
    frames: [],
    unsupported: 0,
    sink: { onFrame: (frame) => tab.frames.push(frame), onUnsupported: () => (tab.unsupported += 1) },
  };
  return tab;
};

const wireId = (id: string): WireModelId => trustedWireModelId(id);

describe("shared running-models worker", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  let streams: OpenStream[];
  let clock: number;
  let host: ReturnType<typeof createFakeSharedWorkerHost>;
  let subscriptions: RunningModelsConnection[];

  beforeEach(() => {
    vi.useFakeTimers();
    streams = [];
    subscriptions = [];
    clock = 0;
    fetchMock = vi.fn((_url: string, init: RequestInit) => {
      const stream = openStream(init.signal);
      streams.push(stream);
      return Promise.resolve(stream.response);
    });
    vi.stubGlobal("fetch", fetchMock);
    host = createFakeSharedWorkerHost(() => clock);
  });

  afterEach(() => {
    // Each client listens to page lifecycle events on the shared test window.
    for (const subscription of subscriptions) subscription.close();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  const subscribe = (sink: RunningModelsSink, openWorker: () => RunningModelsWorker | null) => {
    const subscription = subscribeRunningModels(sink, openWorker);
    subscriptions.push(subscription);
    return subscription;
  };
  const join = (tab: Tab) => subscribe(tab.sink, host.open);

  it("opens one fetch for three subscriptions, and none from the tabs while the worker retries", async () => {
    const tabs = [makeTab(), makeTab(), makeTab()];
    for (const tab of tabs) join(tab);
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    streams[0]?.push('{"running_models":["m"]}');
    await flush();
    expect(tabs.map((tab) => tab.frames.length)).toEqual([1, 1, 1]);

    // A dropped stream is the worker's to retry; the tabs open nothing of their own.
    streams[0]?.close();
    await vi.advanceTimersByTimeAsync(2999);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("opens one fetch per subscription when no worker is available", async () => {
    for (let i = 0; i < 3; i += 1) subscribe(makeTab().sink, () => null);
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("returns an empty projection to a tab joining after a 204 and probes at 60s only while subscribed", async () => {
    fetchMock.mockImplementationOnce(() => Promise.resolve(new Response(null, { status: 204 })));
    const first = makeTab();
    const firstSub = join(first);
    await flush();
    expect(first.unsupported).toBe(1);

    const late = makeTab();
    const lateSub = join(late);
    await flush();
    expect(late.unsupported).toBe(1);
    expect(late.frames).toEqual([]);

    await vi.advanceTimersByTimeAsync(59_999);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);

    firstSub.close();
    lateSub.close();
  });

  it("does not probe after the last subscription leaves before the 60s deadline", async () => {
    fetchMock.mockImplementationOnce(() => Promise.resolve(new Response(null, { status: 204 })));
    const sub = join(makeTab());
    await flush();
    await vi.advanceTimersByTimeAsync(30_000);
    sub.close();
    await vi.advanceTimersByTimeAsync(120_000);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("keeps the last ready frame across a transient disconnect for a tab that joins during the retry wait", async () => {
    const first = makeTab();
    join(first);
    await flush();
    streams[0]?.push('{"running_models":["ready-model"]}');
    await flush();
    streams[0]?.close();
    await vi.advanceTimersByTimeAsync(1000);

    const late = makeTab();
    join(late);
    await flush();
    expect(late.frames).toHaveLength(1);
    expect([...(late.frames[0]?.runningModels ?? [])]).toEqual([wireId("ready-model")]);
  });

  it("aborts, drops the retry and the retained frame on the last close, and ignores a late old request", async () => {
    const first = makeTab();
    const sub = join(first);
    await flush();
    const oldStream = streams[0];
    oldStream?.push('{"running_models":["old"]}');
    await flush();

    sub.close();
    expect(oldStream?.signal?.aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(fetchMock).toHaveBeenCalledTimes(1);

    // Resubscribing starts a fresh stream and must not see the retained frame of the old one.
    const second = makeTab();
    join(second);
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(second.frames).toEqual([]);

    // The aborted request finishing late delivers nothing to anyone.
    oldStream?.push('{"running_models":["stale"]}');
    await flush();
    expect(second.frames).toEqual([]);
    expect(first.frames).toHaveLength(1);
  });

  it("delivers a normal frame with its refresh flag, and replays to a late tab as a refresh without touching others", async () => {
    const a = makeTab();
    join(a);
    await flush();
    streams[0]?.push('{"running_models":["m"],"catalog_refresh_required":true}');
    streams[0]?.push('{"running_models":["m"],"catalog_refresh_required":false}');
    await flush();
    expect(a.frames.map((frame) => frame.catalogRefreshRequired)).toEqual([true, false]);

    const b = makeTab();
    join(b);
    await flush();
    expect(b.frames.map((frame) => frame.catalogRefreshRequired)).toEqual([true]);
    expect(a.frames).toHaveLength(2);
  });

  it("adds the held time to a reported startup elapsed time and leaves unreported models unreported", async () => {
    const a = makeTab();
    join(a);
    await flush();
    clock = 1000;
    streams[0]?.push(
      '{"loading_models":[{"model_id":"reported","loading_elapsed_ms":2000},{"model_id":"unreported"}]}',
    );
    await flush();

    clock = 11_000;
    const b = makeTab();
    join(b);
    await flush();

    const elapsed = b.frames[0]?.startupElapsedByModel;
    expect(elapsed?.get(wireId("reported"))).toBe(12_000);
    expect(elapsed?.has(wireId("unreported"))).toBe(false);
    expect(a.frames[0]?.startupElapsedByModel.get(wireId("reported"))).toBe(2000);
  });

  it("coalesces wake requests from several tabs into one reconnect", async () => {
    const subs = [makeTab(), makeTab(), makeTab()].map(join);
    await flush();
    for (const sub of subs) sub.wake();
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(streams[0]?.signal?.aborted).toBe(true);
  });

  it("reconnects once for wake requests that reach the worker in separate tasks, and again for a later one", async () => {
    const subs = [makeTab(), makeTab(), makeTab()].map(join);
    await flush();
    for (const sub of subs) {
      sub.wake();
      await flush();
    }
    expect(fetchMock).toHaveBeenCalledTimes(2);

    clock = 5000;
    subs[0]?.wake();
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("does not let a wake whose request already ended in 204 swallow a wake within the next second", async () => {
    const tabs = [makeTab(), makeTab()];
    const subs = tabs.map(join);
    await flush();
    fetchMock.mockImplementationOnce(() => Promise.resolve(new Response(null, { status: 204 })));
    subs[0]?.wake();
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(2);

    // The provider became available; the next wake arrives well inside the coalescing window.
    clock = 500;
    subs[1]?.wake();
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(3);
    streams.at(-1)?.push('{"running_models":["m"]}');
    await flush();
    for (const tab of tabs) {
      expect([...(tab.frames.at(-1)?.runningModels ?? [])]).toEqual([wireId("m")]);
    }
  });

  it("releases a page that went away without closing, so the last real close ends the stream", async () => {
    const gone = makeTab();
    join(gone);
    const staying = makeTab();
    const stayingSub = join(staying);
    await flush();
    streams[0]?.push('{"running_models":["old"]}');
    await flush();

    window.dispatchEvent(new Event("pagehide"));
    stayingSub.close();
    expect(streams[0]?.signal?.aborted).toBe(true);

    const next = makeTab();
    join(next);
    await flush();
    expect(next.frames).toEqual([]);
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("rejoins the worker when a page returns from the back/forward cache", async () => {
    const tab = makeTab();
    const sub = join(tab);
    // Another page, which the window events of this test page do not reach.
    const other = host.open();
    await flush();
    streams[0]?.push('{"running_models":["m"]}');
    await flush();

    window.dispatchEvent(new Event("pagehide"));
    window.dispatchEvent(Object.assign(new Event("pageshow"), { persisted: true }));
    await flush();
    expect(tab.frames.at(-1)?.catalogRefreshRequired).toBe(true);
    expect(host.attachedCount).toBe(3);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    sub.close();
    other.port.postMessage("close");
  });

  it("opens its own connection only for a tab whose worker errors before its first message", async () => {
    const quietWorker: RunningModelsWorker = {
      port: { postMessage: () => undefined, onmessage: null, close: () => undefined },
      onerror: null,
    };
    const broken = makeTab();
    subscribe(broken.sink, () => quietWorker);
    join(makeTab());
    await flush();
    // The healthy tab opened the shared stream; the broken tab has not opened anything yet.
    expect(fetchMock).toHaveBeenCalledTimes(1);

    quietWorker.onerror?.(new ErrorEvent("error"));
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("does not degrade a tab when an error follows the worker's first message", async () => {
    const opened: RunningModelsWorker[] = [];
    subscribe(makeTab().sink, () => {
      const worker = host.open();
      opened.push(worker);
      return worker;
    });
    await flush();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    opened[0]?.onerror?.(new ErrorEvent("error"));
    fetchMock.mockRejectedValueOnce(new Error("network"));
    streams[0]?.close();
    await vi.advanceTimersByTimeAsync(3000);
    // The worker's own retry is the only new request; the tab opened none.
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});

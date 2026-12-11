import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode, StrictMode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import models from "@/locales/en/chat/models.json";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { startupProgressPercent } from "./runningModelsFrame";
import {
  RunningModelsProvider,
  useLoadingElapsedMs,
  useLoadingModels,
  usePausedModels,
  useRunningModels,
} from "./useRunningModels";

const notify = vi.hoisted(() => vi.fn());
vi.mock("@/hooks/useNotifications", () => ({ useOptionalNotificationActions: () => ({ notify }) }));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { subscribe: vi.fn(() => () => undefined) },
}));

let queryClient = new QueryClient();

const wrapper = ({ children }: { children: ReactNode }) =>
  createElement(QueryClientProvider, { client: queryClient }, createElement(RunningModelsProvider, null, children));

const id = trustedWireModelId;

function controllableSse() {
  const encoder = new TextEncoder();
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c;
    },
  });
  return {
    response: () => new Response(stream, { status: 200, headers: { "Content-Type": "text/event-stream" } }),
    push: async (payload: string) => {
      await act(async () => {
        controller.enqueue(encoder.encode(`data: ${payload}\n\n`));
        await new Promise((resolve) => setTimeout(resolve, 10));
      });
    },
    close: () => controller.close(),
  };
}

const READY_A_LOADING_B =
  '{"running_models":["a"],"loading_models":[{"model_id":"b","progress_fraction":0.5,"message":"warming"}],"catalog_refresh_required":false}';

describe("RunningModelsProvider startup projection", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  let invalidate: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    invalidate = vi.spyOn(queryClient, "invalidateQueries").mockResolvedValue(undefined);
  });

  afterEach(() => {
    queryClient.clear();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  const mount = async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    const view = renderHook(() => ({ running: useRunningModels().runningModels, loading: useLoadingModels() }), {
      wrapper,
    });
    await sse.push(READY_A_LOADING_B);
    await waitFor(() => expect(view.result.current.loading.size).toBe(1));
    return { sse, view };
  };

  it("replaces ready and loading together and keeps progress and message", async () => {
    const { view } = await mount();
    expect([...view.result.current.running]).toEqual(["a"]);
    expect(view.result.current.loading.get(id("b"))).toEqual({ progressFraction: 0.5, message: "warming" });
  });

  it("publishes progress and message changes even when ready IDs are unchanged", async () => {
    const { sse, view } = await mount();
    await sse.push(
      '{"running_models":["a"],"loading_models":[{"model_id":"b","progress_fraction":0.75,"message":"almost"}],"catalog_refresh_required":false}',
    );
    expect(view.result.current.loading.get(id("b"))).toEqual({ progressFraction: 0.75, message: "almost" });
  });

  it.each([
    ["ready transition", '{"running_models":["a","b"],"loading_models":[]}', ["a", "b"]],
    ["stopped or disappeared", '{"running_models":["a"],"loading_models":[]}', ["a"]],
    ["empty snapshot", '{"running_models":[],"loading_models":[]}', []],
    ["legacy frame without loading_models", '{"running_models":["a","b"]}', ["a", "b"]],
    ["omitted ready IDs", '{"loading_models":[]}', []],
  ])("clears loading detail on %s", async (_name, payload, ready) => {
    const { sse, view } = await mount();
    await sse.push(payload);
    expect([...view.result.current.running]).toEqual(ready);
    expect(view.result.current.loading.size).toBe(0);
  });

  it.each([
    ["zero", "0", 0],
    ["one", "1", 1],
    ["0.375", "0.375", 0.375],
  ])("keeps %s as a determinate fraction", async (_name, raw, expected) => {
    const { sse, view } = await mount();
    await sse.push(`{"running_models":[],"loading_models":[{"model_id":"b","progress_fraction":${raw}}]}`);
    expect(view.result.current.loading.get(id("b"))).toEqual({ progressFraction: expected, message: null });
  });

  it.each([
    ["negative", '"progress_fraction":-0.1'],
    ["above one", '"progress_fraction":1.5'],
    ["boolean", '"progress_fraction":true'],
    ["string", '"progress_fraction":"0.5"'],
    ["null", '"progress_fraction":null'],
    ["absent", '"x":1'],
  ])("degrades %s progress to unknown without dropping the startup", async (_name, field) => {
    const { sse, view } = await mount();
    await sse.push(`{"running_models":[],"loading_models":[{"model_id":"b",${field},"message":"hi"}]}`);
    expect(view.result.current.loading.get(id("b"))).toEqual({ progressFraction: null, message: "hi" });
  });

  it.each([
    ["empty", '""'],
    ["null", "null"],
    ["number", "7"],
  ])("treats a %s message as absent", async (_name, raw) => {
    const { sse, view } = await mount();
    await sse.push(
      `{"running_models":[],"loading_models":[{"model_id":"b","progress_fraction":0.1,"message":${raw}}]}`,
    );
    expect(view.result.current.loading.get(id("b"))).toEqual({ progressFraction: 0.1, message: null });
  });

  it("truncates an over-long message to the contract cap", async () => {
    const { sse, view } = await mount();
    await sse.push(`{"running_models":[],"loading_models":[{"model_id":"b","message":"${"x".repeat(600)}"}]}`);
    expect(view.result.current.loading.get(id("b"))?.message).toBe("x".repeat(500));
  });

  it.each([
    ["null loading", '{"running_models":[],"loading_models":null}'],
    ["object loading", '{"running_models":[],"loading_models":{}}'],
    ["null ready", '{"running_models":null,"loading_models":[]}'],
    ["string ready", '{"running_models":"a","loading_models":[]}'],
    ["entry not an object", '{"running_models":[],"loading_models":["b"]}'],
    ["entry without id", '{"running_models":[],"loading_models":[{"progress_fraction":0.1}]}'],
    ["empty entry id", '{"running_models":[],"loading_models":[{"model_id":""}]}'],
    ["numeric entry id", '{"running_models":[],"loading_models":[{"model_id":3}]}'],
    ["duplicate loading ids", '{"running_models":[],"loading_models":[{"model_id":"b"},{"model_id":"b"}]}'],
    ["ready/loading overlap", '{"running_models":["b"],"loading_models":[{"model_id":"b"}]}'],
    ["non-object frame", "[]"],
    ["invalid JSON", "{nope"],
  ])("retains both snapshots and skips catalog refresh for %s", async (_name, payload) => {
    const { sse, view } = await mount();
    await sse.push(payload.replace(/}$/, ',"catalog_refresh_required":true}'));
    await sse.push(payload);
    expect([...view.result.current.running]).toEqual(["a"]);
    expect(view.result.current.loading.get(id("b"))).toEqual({ progressFraction: 0.5, message: "warming" });
    expect(invalidate).not.toHaveBeenCalled();
  });

  it.each([
    ["omitted", ""],
    ["null", ',"catalog_refresh_required":null'],
    ["false", ',"catalog_refresh_required":false'],
    ["string", ',"catalog_refresh_required":"true"'],
    ["number", ',"catalog_refresh_required":1'],
    ["object", ',"catalog_refresh_required":{}'],
    ["array", ',"catalog_refresh_required":[true]'],
  ])("applies both snapshots without invalidation for a %s refresh value", async (_name, refresh) => {
    const { sse, view } = await mount();
    await sse.push(`{"running_models":["c"],"loading_models":[{"model_id":"d","progress_fraction":0.2}]${refresh}}`);
    expect([...view.result.current.running]).toEqual(["c"]);
    expect([...view.result.current.loading.keys()]).toEqual(["d"]);
    expect(invalidate).not.toHaveBeenCalled();
  });

  it("invalidates the catalog for a literal true and still applies both snapshots", async () => {
    const { sse, view } = await mount();
    await sse.push('{"running_models":["c"],"loading_models":[],"catalog_refresh_required":true}');
    expect(view.result.current.loading.size).toBe(0);
    expect(invalidate).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.MODELS });
  });

  it("retains snapshots on normal EOF and replaces them after reconnect", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { sse, view } = await mount();
    const next = controllableSse();
    fetchMock.mockResolvedValueOnce(next.response());
    sse.close();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(10);
    });
    expect(view.result.current.loading.size).toBe(1);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3100);
    });
    await next.push('{"running_models":[],"loading_models":[]}');
    expect(view.result.current.loading.size).toBe(0);
    expect(view.result.current.running.size).toBe(0);
  });

  it("clears both snapshots on HTTP 204", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { sse, view } = await mount();
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    sse.close();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3100);
    });
    expect(view.result.current.loading.size).toBe(0);
    expect(view.result.current.running.size).toBe(0);
  });

  it("ignores frames and catalog effects from a stream after unmount", async () => {
    const { sse, view } = await mount();
    view.unmount();
    await sse.push('{"running_models":[],"loading_models":[],"catalog_refresh_required":true}');
    expect(invalidate).not.toHaveBeenCalled();
  });

  it("returns an empty loading map outside the provider", () => {
    const { result } = renderHook(() => useLoadingModels());
    expect(result.current.size).toBe(0);
  });
});

describe("RunningModelsProvider ready notification", () => {
  let nowMs = 0;

  beforeEach(() => {
    notify.mockReset();
    nowMs = 1000;
    vi.spyOn(performance, "now").mockImplementation(() => nowMs);
    vi.stubGlobal("fetch", vi.fn());
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  });

  afterEach(() => {
    queryClient.clear();
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const mountSse = () => {
    const sse = controllableSse();
    vi.mocked(fetch).mockResolvedValueOnce(sse.response());
    const view = renderHook(() => useLoadingModels(), { wrapper });
    return { sse, view };
  };
  const loadingFrame = (elapsed: string) =>
    `{"running_models":[],"loading_models":[{"model_id":"b","loading_elapsed_ms":${elapsed}}]}`;

  it("notifies once with the anchor-derived duration on loading to ready", async () => {
    const { sse } = mountSse();
    await sse.push(loadingFrame("4000"));
    nowMs = 6000;
    await sse.push('{"running_models":["b"],"loading_models":[]}');
    await sse.push('{"running_models":["b"],"loading_models":[]}');
    expect(notify).toHaveBeenCalledTimes(1);
    expect(notify).toHaveBeenCalledWith(
      expect.objectContaining({ level: "success", message: "Model b is ready (observed 00:09 since loading began)" }),
    );
  });

  it("is silent for a first-frame ready model and for a loading model that vanishes", async () => {
    const { sse } = mountSse();
    await sse.push('{"running_models":["a"],"loading_models":[]}');
    await sse.push(loadingFrame("100"));
    await sse.push('{"running_models":["a"],"loading_models":[]}');
    expect(notify).not.toHaveBeenCalled();
  });

  it("does not rewind across a lower reported value and falls back without the field", async () => {
    const { sse } = mountSse();
    await sse.push(loadingFrame("60000"));
    nowMs = 2000;
    await sse.push(loadingFrame("1000"));
    nowMs = 3000;
    await sse.push('{"running_models":["b"],"loading_models":[]}');
    expect(notify).toHaveBeenLastCalledWith(expect.objectContaining({ message: expect.stringContaining("01:02") }));

    notify.mockReset();
    const legacy = mountSse();
    await legacy.sse.push('{"running_models":[],"loading_models":[{"model_id":"c"}]}');
    nowMs = 8000;
    await legacy.sse.push('{"running_models":["c"],"loading_models":[]}');
    expect(notify).toHaveBeenCalledWith(expect.objectContaining({ message: expect.stringContaining("00:05") }));
  });

  it("re-reads the elapsed time every second while loading and returns null after ready", async () => {
    vi.useFakeTimers({
      shouldAdvanceTime: true,
      toFake: ["setTimeout", "clearTimeout", "setInterval", "clearInterval"],
    });
    const sse = controllableSse();
    vi.mocked(fetch).mockResolvedValueOnce(sse.response());
    const view = renderHook(() => useLoadingElapsedMs(trustedWireModelId("b")), { wrapper });
    await sse.push(loadingFrame("4000"));
    expect(view.result.current).toBe(4000);
    nowMs = 4000;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1000);
    });
    expect(view.result.current).toBe(7000);
    await sse.push('{"running_models":["b"],"loading_models":[]}');
    expect(view.result.current).toBeNull();
    vi.useRealTimers();
  });

  it("notifies once under StrictMode", async () => {
    const sse = controllableSse();
    vi.mocked(fetch).mockResolvedValue(sse.response());
    const strictWrapper = ({ children }: { children: ReactNode }) =>
      createElement(StrictMode, null, createElement(wrapper, null, children));
    renderHook(() => useLoadingModels(), { wrapper: strictWrapper });
    await sse.push(loadingFrame("4000"));
    nowMs = 3000;
    await sse.push('{"running_models":["b"],"loading_models":[]}');
    expect(notify).toHaveBeenCalledTimes(1);
    expect(notify).toHaveBeenCalledWith(expect.objectContaining({ message: expect.stringContaining("00:06") }));
  });

  it("includes the disconnected time when the model becomes ready across a reconnect", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true, toFake: ["setTimeout", "clearTimeout"] });
    const { sse } = mountSse();
    await sse.push(loadingFrame("2000"));
    const next = controllableSse();
    vi.mocked(fetch).mockResolvedValueOnce(next.response());
    sse.close();
    nowMs = 11_000;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3100);
    });
    await next.push('{"running_models":["b"],"loading_models":[]}');
    vi.useRealTimers();
    expect(notify).toHaveBeenCalledTimes(1);
    expect(notify).toHaveBeenCalledWith(expect.objectContaining({ message: expect.stringContaining("00:12") }));
  });

  it("keeps the load API success message an acknowledgement, not a completion claim", () => {
    expect(models.loadSuccess).toBe("Starting model {{model}}");
  });

  it("drops anchors on HTTP 204 so a later ready does not notify", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const { sse } = mountSse();
    await sse.push(loadingFrame("100"));
    vi.mocked(fetch).mockResolvedValueOnce(new Response(null, { status: 204 }));
    sse.close();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3100);
    });
    const next = controllableSse();
    vi.mocked(fetch).mockResolvedValueOnce(next.response());
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    await next.push('{"running_models":["b"],"loading_models":[]}');
    vi.useRealTimers();
    expect(notify).not.toHaveBeenCalled();
  });
});

describe("startupProgressPercent", () => {
  it.each([
    [0, 0],
    [1, 100],
    [0.375, 38],
    [0.285, 28],
    [0.996, 100],
  ])("maps %s to %s percent", (fraction, percent) => {
    expect(startupProgressPercent(fraction)).toBe(percent);
  });
});

describe("RunningModelsProvider paused projection", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    vi.spyOn(queryClient, "invalidateQueries").mockResolvedValue(undefined);
  });

  afterEach(() => {
    queryClient.clear();
    vi.unstubAllGlobals();
  });

  it("publishes paused models, then clears them when a later frame resumes or omits the field", async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    const view = renderHook(() => usePausedModels(), { wrapper });
    await sse.push(
      '{"running_models":[],"loading_models":[],"paused_models":["p/a"],"catalog_refresh_required":false}',
    );
    await waitFor(() => expect([...view.result.current]).toEqual(["p/a"]));
    await sse.push('{"running_models":[],"loading_models":[],"paused_models":[],"catalog_refresh_required":false}');
    await waitFor(() => expect(view.result.current.size).toBe(0));
    await sse.push('{"running_models":[],"loading_models":[],"paused_models":["p/a"]}');
    await waitFor(() => expect(view.result.current.size).toBe(1));
    // A frame from a backend that does not report pause means nothing is paused.
    await sse.push('{"running_models":[],"loading_models":[]}');
    await waitFor(() => expect(view.result.current.size).toBe(0));
  });

  it("drops a malformed paused_models field with the whole frame and keeps the last state", async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    const view = renderHook(() => usePausedModels(), { wrapper });
    await sse.push('{"running_models":[],"loading_models":[],"paused_models":["p/a"]}');
    await waitFor(() => expect(view.result.current.size).toBe(1));
    await sse.push('{"running_models":[],"loading_models":[],"paused_models":"p/a"}');
    expect([...view.result.current]).toEqual(["p/a"]);
  });
});

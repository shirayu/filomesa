import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { crossTabEventService } from "@/services/crossTabEventBus";
import { CROSS_TAB_EVENT_TYPE } from "@/services/crossTabEvents";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { RunningModelsProvider, useRunningModels } from "./useRunningModels";

const settingsWake = vi.hoisted((): { active: boolean; handler: () => void } => ({
  active: false,
  handler: () => undefined,
}));

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: vi.fn((_type: string, handler: () => void) => {
      settingsWake.active = true;
      settingsWake.handler = handler;
      return () => {
        settingsWake.active = false;
        settingsWake.handler = () => undefined;
      };
    }),
  },
}));

let queryClient = new QueryClient();

const wrapper = ({ children }: { children: ReactNode }) =>
  createElement(QueryClientProvider, { client: queryClient }, createElement(RunningModelsProvider, null, children));

function makeSseStream(chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) {
        controller.enqueue(encoder.encode(chunk));
      }
      controller.close();
    },
  });
}

const okResponse = (stream: ReadableStream<Uint8Array>) =>
  new Response(stream, { status: 200, headers: { "Content-Type": "text/event-stream" } });

describe("useRunningModels", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  });

  afterEach(() => {
    queryClient.clear();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("parses a single SSE frame and updates running models", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(makeSseStream(['data: {"running_models":["model-a"]}\n\n'])));

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(result.current.runningModels.has(trustedWireModelId("model-a"))).toBe(true));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledWith(
      expect.stringContaining("/api/models/running/stream"),
      expect.objectContaining({ credentials: "include" }),
    );
  });

  it("handles chunk-split data arriving in multiple reads", async () => {
    const encoder = new TextEncoder();
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        controller.enqueue(encoder.encode('data: {"running'));
        controller.enqueue(encoder.encode('_models":["model-b"]}\n\n'));
        controller.close();
      },
    });
    fetchMock.mockResolvedValueOnce(okResponse(stream));

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(result.current.runningModels.has(trustedWireModelId("model-b"))).toBe(true));
  });

  it("handles CRLF line endings", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(makeSseStream(['data: {"running_models":["model-crlf"]}\r\n\r\n'])));

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(result.current.runningModels.has(trustedWireModelId("model-crlf"))).toBe(true));
  });

  it("keeps the same Set instance when models are unchanged", async () => {
    fetchMock.mockResolvedValueOnce(
      okResponse(
        makeSseStream([
          'data: {"running_models":["model-a","model-b"]}\n\ndata: {"running_models":["model-b","model-a"]}\n\n',
        ]),
      ),
    );

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(result.current.runningModels.size).toBe(2));
    const first = result.current.runningModels;

    // Second frame has same models in different order — Set should be referentially equal
    await act(async () => {
      await Promise.resolve();
    });

    expect(result.current.runningModels).toBe(first);
  });

  it("reconnects after 3 seconds when stream ends unexpectedly", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    // Resolve the second fetch after reconnect
    let resolveSecond!: (r: Response) => void;
    const secondFetchPromise = new Promise<Response>((res) => {
      resolveSecond = res;
    });

    fetchMock
      .mockResolvedValueOnce(okResponse(makeSseStream([]))) // closes immediately
      .mockReturnValueOnce(secondFetchPromise);

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    // Wait for first fetch to be called and stream to end
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    // Advance fake timers to trigger reconnect
    await act(async () => {
      vi.advanceTimersByTime(3000);
    });

    // Resolve second fetch with actual model data
    resolveSecond(okResponse(makeSseStream(['data: {"running_models":["model-c"]}\n\n'])));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(result.current.runningModels.has(trustedWireModelId("model-c"))).toBe(true));
  });

  it("clears stale models on 204, suspends short retries, and resumes on the capability probe", async () => {
    vi.useFakeTimers();
    fetchMock
      .mockResolvedValueOnce(okResponse(makeSseStream(['data: {"running_models":["model-before"]}\n\n'])))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(okResponse(makeSseStream(['data: {"running_models":["model-after"]}\n\n'])));

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(result.current.runningModels.has(trustedWireModelId("model-before"))).toBe(true);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(result.current.runningModels.size).toBe(0);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(59_999);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(result.current.runningModels.has(trustedWireModelId("model-after"))).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(3);
  });

  it("resumes the suspended capability check on window focus and resets the probe delay", async () => {
    vi.useFakeTimers();
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    const { unmount } = renderHook(() => useRunningModels(), { wrapper });
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(30_000);
    });
    await act(async () => {
      window.dispatchEvent(new Event("focus"));
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);

    await act(async () => {
      await vi.advanceTimersByTimeAsync(59_999);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(1);
    });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    unmount();
  });

  it("ignores a delayed update from a subscription replaced by a settings wakeup", async () => {
    let oldStreamController!: ReadableStreamDefaultController<Uint8Array>;
    const oldStream = new ReadableStream<Uint8Array>({
      start(controller) {
        oldStreamController = controller;
      },
    });
    fetchMock.mockResolvedValueOnce(okResponse(oldStream)).mockResolvedValueOnce(new Response(null, { status: 204 }));

    const { result } = renderHook(() => useRunningModels(), { wrapper });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const encoder = new TextEncoder();
    await act(async () => {
      oldStreamController.enqueue(encoder.encode('data: {"running_models":["model-current"]}\n\n'));
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(result.current.runningModels.has(trustedWireModelId("model-current"))).toBe(true);

    act(() => settingsWake.handler?.());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(fetchMock.mock.calls[0]?.[1]?.signal?.aborted).toBe(true);
    expect(result.current.runningModels.size).toBe(0);

    await act(async () => {
      oldStreamController.enqueue(encoder.encode('data: {"running_models":["stale-model"]}\n\n'));
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(result.current.runningModels.size).toBe(0);
  });

  it("coalesces settings and visibility wakeups while suspended and clears the probe on disposal", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fetchMock.mockResolvedValue(new Response(null, { status: 204 }));

    const { unmount } = renderHook(() => useRunningModels(), { wrapper });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    expect(crossTabEventService.subscribe).toHaveBeenCalledWith(
      CROSS_TAB_EVENT_TYPE.SETTINGS_CHANGED,
      expect.any(Function),
    );
    act(() => {
      settingsWake.handler();
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    await act(async () => {
      await Promise.resolve();
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);

    unmount();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(60_000);
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(settingsWake.active).toBe(false);
  });

  it("reconnects after HTTP error", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    let resolveSecond!: (r: Response) => void;
    const secondFetchPromise = new Promise<Response>((res) => {
      resolveSecond = res;
    });

    fetchMock.mockResolvedValueOnce(new Response(null, { status: 500 })).mockReturnValueOnce(secondFetchPromise);

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    await act(async () => {
      vi.advanceTimersByTime(3000);
    });

    resolveSecond(okResponse(makeSseStream(['data: {"running_models":["model-d"]}\n\n'])));

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    await waitFor(() => expect(result.current.runningModels.has(trustedWireModelId("model-d"))).toBe(true));
  });

  it("aborts fetch on unmount and does not reconnect", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    // A stream that never closes
    const stream = new ReadableStream<Uint8Array>({ start() {} });
    fetchMock.mockResolvedValueOnce(okResponse(stream));

    const { unmount } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    unmount();

    // Advance well past reconnect delay — should not trigger another fetch
    await act(async () => {
      vi.advanceTimersByTime(10000);
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("ignores non-data SSE fields and comments", async () => {
    fetchMock.mockResolvedValueOnce(
      okResponse(
        makeSseStream([': this is a comment\nevent: modelStatus\nid: 1\ndata: {"running_models":["model-e"]}\n\n']),
      ),
    );

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(result.current.runningModels.has(trustedWireModelId("model-e"))).toBe(true));
  });

  it("ignores malformed JSON frames and continues processing subsequent valid frames", async () => {
    fetchMock.mockResolvedValueOnce(
      okResponse(
        makeSseStream([
          // invalid JSON frame followed by a valid one
          'data: not-valid-json\n\ndata: {"running_models":["model-f"]}\n\n',
        ]),
      ),
    );

    const { result } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(result.current.runningModels.has(trustedWireModelId("model-f"))).toBe(true));
  });

  it("does not reconnect when fetch itself throws after unmount", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });

    // First call: never-closing stream so the hook stays in consumeStream
    const neverEndingStream = new ReadableStream<Uint8Array>({ start() {} });
    // Second call (if reconnect were attempted): would increment call count
    fetchMock
      .mockResolvedValueOnce(okResponse(neverEndingStream))
      .mockRejectedValueOnce(new DOMException("The operation was aborted.", "AbortError"));

    const { unmount } = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    // Abort via unmount — sets abortedRef = true before the catch block can run
    unmount();

    await act(async () => {
      vi.advanceTimersByTime(10000);
    });

    // No reconnect should have been scheduled
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("does not log an AbortError from a controlled SSE shutdown", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const consoleErrorSpy = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const abortError = new DOMException("signal is aborted without reason", "AbortError");

    fetchMock.mockRejectedValueOnce(abortError);

    const view = renderHook(() => useRunningModels(), { wrapper });

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    await vi.advanceTimersByTimeAsync(3000);

    expect(consoleErrorSpy).not.toHaveBeenCalled();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    view.unmount();
    consoleErrorSpy.mockRestore();
  });

  it("shares one SSE connection across multiple consumers in the same provider", async () => {
    fetchMock.mockResolvedValueOnce(okResponse(makeSseStream(['data: {"running_models":["shared-model"]}\n\n'])));

    // biome-ignore lint/correctness/noComponentHookFactories: This component is scoped to one test fixture.
    const Consumer = ({ testId }: { testId: string }) => {
      const { runningModels } = useRunningModels();
      return createElement(
        "div",
        { "data-testid": testId },
        runningModels.has(trustedWireModelId("shared-model")) ? "running" : "stopped",
      );
    };

    const view = render(
      createElement(
        wrapper,
        null,
        createElement(Consumer, { testId: "first" }),
        createElement(Consumer, { testId: "second" }),
      ),
    );

    await waitFor(() => expect(view.getByTestId("first").textContent).toBe("running"));
    expect(view.getByTestId("second").textContent).toBe("running");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

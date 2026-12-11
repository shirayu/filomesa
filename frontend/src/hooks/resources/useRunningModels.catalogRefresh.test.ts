import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { useModels } from "./useModels";
import { RunningModelsProvider, useRunningModels } from "./useRunningModels";

type ApiQueryOptions = {
  queryKey: readonly unknown[];
  queryFn: (signal: AbortSignal) => Promise<unknown>;
  enabled?: boolean;
  staleTime?: number;
  gcTime?: number;
};

const { listModelsApiModelsGet } = vi.hoisted(() => ({ listModelsApiModelsGet: vi.fn() }));

vi.mock("@/hooks/api/useApiQuery", async () => {
  const { useQuery } = await vi.importActual<typeof import("@tanstack/react-query")>("@tanstack/react-query");
  return {
    useApiQuery: (options: ApiQueryOptions) =>
      useQuery({
        queryKey: options.queryKey,
        queryFn: ({ signal }) => options.queryFn(signal),
        enabled: options.enabled,
        staleTime: options.staleTime,
        gcTime: options.gcTime,
        retry: false,
      }),
  };
});

vi.mock("../useUserSetting", () => ({
  useUserSetting: () => ({ setting: { settings: { model_runtime: { default_model: null } } }, isLoading: false }),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({ updateModelRuntimeSetting: vi.fn() }),
}));

vi.mock("@/types/api/sdk.gen", () => ({ listModelsApiModelsGet }));
vi.mock("@/lib/api-client", () => ({ apiClient: {} }));
vi.mock("react-i18next", () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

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

const okResponse = (stream: ReadableStream<Uint8Array>) =>
  new Response(stream, { status: 200, headers: { "Content-Type": "text/event-stream" } });

const makeModel = (id: string): ModelResponse => ({
  id: trustedWireModelId(id),
  name: id,
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
  model_match_key: trustedModelMatchKey(`mm1:${id}`),
});

const modelsResult = (ids: string[]) => ({
  data: { models: ids.map(makeModel), availability: "available" },
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});

type Deferred<T> = { promise: Promise<T>; resolve: (value: T) => void; reject: (reason: unknown) => void };

const deferred = <T>(): Deferred<T> => {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
};

// An SSE response whose frames are pushed by the test, one barrier at a time.
function controllableSse() {
  const encoder = new TextEncoder();
  let controller!: ReadableStreamDefaultController<Uint8Array>;
  const stream = new ReadableStream<Uint8Array>({
    start(c) {
      controller = c;
    },
  });
  return {
    response: () => okResponse(stream),
    push: async (payload: string) => {
      await act(async () => {
        controller.enqueue(encoder.encode(`data: ${payload}\n\n`));
        await new Promise((resolve) => setTimeout(resolve, 10));
      });
    },
    close: () => controller.close(),
  };
}

const settle = () =>
  act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 30));
  });

const modelIds = (models: ModelResponse[]) => models.map((model) => model.id);

describe("RunningModelsProvider catalog refresh", () => {
  let fetchMock: ReturnType<typeof vi.fn>;

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    listModelsApiModelsGet.mockReset();
  });

  afterEach(() => {
    queryClient.clear();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  const mountWithSse = async (initialModels: string[] = ["model-a"]) => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(initialModels));
    const view = renderHook(() => useModels(), { wrapper });
    await waitFor(() => expect(view.result.current.hasReceivedData).toBe(true));
    return { sse, view };
  };

  it("refetches the models query on a true frame even when ready IDs are unchanged", async () => {
    const { sse, view } = await mountWithSse();
    await sse.push('{"running_models":["model-a"],"catalog_refresh_required":false}');
    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-a", "model-b"]));

    await sse.push('{"running_models":["model-a"],"catalog_refresh_required":true}');

    await waitFor(() => expect(modelIds(view.result.current.availableModels)).toEqual(["model-a", "model-b"]));
    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(2);
  });

  it.each([
    ["false", '{"running_models":["model-a"],"catalog_refresh_required":false}'],
    ["missing", '{"running_models":["model-a"]}'],
    ["string", '{"running_models":["model-a"],"catalog_refresh_required":"true"}'],
    ["number", '{"running_models":["model-a"],"catalog_refresh_required":1}'],
    ["null", '{"running_models":["model-a"],"catalog_refresh_required":null}'],
    ["malformed running_models", '{"running_models":"model-a","catalog_refresh_required":true}'],
    ["invalid JSON", "not-json"],
  ])("does not refetch for a %s refresh signal", async (_name, payload) => {
    const { sse } = await mountWithSse();

    await sse.push(payload);
    await settle();

    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(1);
  });

  it("does not refetch for a runtime-only update but refreshes a coalesced true update", async () => {
    const { sse, view } = await mountWithSse();
    await sse.push('{"running_models":["model-a"],"catalog_refresh_required":false}');
    await sse.push('{"running_models":[],"catalog_refresh_required":false}');
    await settle();
    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(1);

    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-a", "model-c"]));
    await sse.push('{"running_models":["model-c"],"catalog_refresh_required":true}');

    await waitFor(() => expect(modelIds(view.result.current.availableModels)).toEqual(["model-a", "model-c"]));
    expect(view.result.current.runningModels.has(trustedWireModelId("model-c"))).toBe(true);
  });

  it("converges to the current catalog when a true frame arrives during the initial fetch", async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    const first = deferred<ReturnType<typeof modelsResult>>();
    const second = deferred<ReturnType<typeof modelsResult>>();
    listModelsApiModelsGet.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise);
    const view = renderHook(() => useModels(), { wrapper });
    await waitFor(() => expect(listModelsApiModelsGet).toHaveBeenCalledTimes(1));

    await sse.push('{"running_models":[],"catalog_refresh_required":true}');
    await act(async () => {
      first.resolve(modelsResult(["model-a"]));
    });

    await waitFor(() => expect(listModelsApiModelsGet).toHaveBeenCalledTimes(2));
    await act(async () => {
      second.resolve(modelsResult(["model-a", "model-b"]));
    });
    await waitFor(() => expect(modelIds(view.result.current.availableModels)).toEqual(["model-a", "model-b"]));
    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(2);
  });

  it("converges to the newest catalog when true frames arrive during a refetch", async () => {
    const { sse, view } = await mountWithSse();
    const second = deferred<ReturnType<typeof modelsResult>>();
    const third = deferred<ReturnType<typeof modelsResult>>();
    listModelsApiModelsGet.mockReturnValueOnce(second.promise).mockReturnValueOnce(third.promise);

    await sse.push('{"running_models":[],"catalog_refresh_required":true}');
    await waitFor(() => expect(listModelsApiModelsGet).toHaveBeenCalledTimes(2));
    await sse.push('{"running_models":[],"catalog_refresh_required":true}');
    await act(async () => {
      second.resolve(modelsResult(["model-a", "model-b"]));
      third.resolve(modelsResult(["model-a", "model-b", "model-c"]));
    });

    await waitFor(() =>
      expect(modelIds(view.result.current.availableModels)).toEqual(["model-a", "model-b", "model-c"]),
    );
    await settle();
    expect(modelIds(view.result.current.availableModels)).toEqual(["model-a", "model-b", "model-c"]);
  });

  it("keeps the selected model when it remains and falls back when it is deleted", async () => {
    const { sse, view } = await mountWithSse(["model-a", "model-b"]);
    await waitFor(() => expect(view.result.current.selectedModel).toBe("model-a"));

    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-c", "model-a"]));
    await sse.push('{"running_models":[],"catalog_refresh_required":true}');
    await waitFor(() => expect(modelIds(view.result.current.availableModels)).toEqual(["model-c", "model-a"]));
    expect(view.result.current.selectedModel).toBe("model-a");

    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-c", "model-d"]));
    await sse.push('{"running_models":[],"catalog_refresh_required":true}');
    await waitFor(() => expect(view.result.current.selectedModel).toBe("model-c"));
  });

  it("retains the previous catalog when the refetch fails", async () => {
    const { sse, view } = await mountWithSse(["model-a", "model-b"]);
    listModelsApiModelsGet.mockRejectedValueOnce(new Error("catalog unavailable"));

    await sse.push('{"running_models":[],"catalog_refresh_required":true}');

    await waitFor(() => expect(view.result.current.queryError).not.toBeNull());
    expect(modelIds(view.result.current.availableModels)).toEqual(["model-a", "model-b"]);
    expect(view.result.current.hasReceivedData).toBe(true);
  });

  it("refreshes from a true frame on the first frame after reconnection", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const first = controllableSse();
    const second = controllableSse();
    fetchMock.mockResolvedValueOnce(first.response()).mockResolvedValueOnce(second.response());
    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-a"]));
    const view = renderHook(() => useModels(), { wrapper });
    await waitFor(() => expect(view.result.current.hasReceivedData).toBe(true));

    first.close();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-a", "model-b"]));
    await second.push('{"running_models":[],"catalog_refresh_required":true}');

    await waitFor(() => expect(modelIds(view.result.current.availableModels)).toEqual(["model-a", "model-b"]));
  });

  it("marks an unobserved models query stale without fetching", async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    queryClient.setQueryData(CACHE_KEYS.MODELS, { models: [], availability: null, partialErrors: [] });
    renderHook(() => useRunningModels(), { wrapper });
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    await sse.push('{"running_models":[],"catalog_refresh_required":true}');

    expect(listModelsApiModelsGet).not.toHaveBeenCalled();
    expect(queryClient.getQueryState(CACHE_KEYS.MODELS)?.isInvalidated).toBe(true);
  });

  it("ignores a true frame from a stream replaced by a settings wakeup", async () => {
    const { sse: oldSse } = await mountWithSse();
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    act(() => settingsWake.handler());
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));

    await oldSse.push('{"running_models":[],"catalog_refresh_required":true}');
    await settle();

    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(1);
  });

  it("ignores a true frame delivered after the provider is disposed", async () => {
    const { sse, view } = await mountWithSse();

    view.unmount();
    await sse.push('{"running_models":[],"catalog_refresh_required":true}');
    await settle();

    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(1);
  });
});

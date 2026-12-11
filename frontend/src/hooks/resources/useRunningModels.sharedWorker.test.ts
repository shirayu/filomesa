import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { act, render, renderHook, waitFor } from "@testing-library/react";
import { createElement, type ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import type { ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import type { RunningModelsWorker } from "./runningModelsClient";
import { createFakeSharedWorkerHost } from "./runningModelsWorker.testUtils";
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
vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: { subscribe: vi.fn(() => () => undefined) },
}));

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

const encoder = new TextEncoder();

function controllableSse() {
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
  };
}

const settle = () =>
  act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 30));
  });

const tabWrapper =
  (client: QueryClient) =>
  ({ children }: { children: ReactNode }) =>
    createElement(QueryClientProvider, { client }, createElement(RunningModelsProvider, null, children));

const newClient = () => new QueryClient({ defaultOptions: { queries: { retry: false } } });

describe("RunningModelsProvider with a shared worker", () => {
  let fetchMock: ReturnType<typeof vi.fn>;
  let clients: QueryClient[];

  beforeEach(() => {
    fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const host = createFakeSharedWorkerHost();
    vi.stubGlobal(
      "SharedWorker",
      class {
        port: RunningModelsWorker["port"];
        onerror: RunningModelsWorker["onerror"];
        constructor() {
          ({ port: this.port, onerror: this.onerror } = host.open());
        }
      },
    );
    clients = [];
    listModelsApiModelsGet.mockReset();
  });

  afterEach(() => {
    for (const client of clients) client.clear();
    vi.unstubAllGlobals();
  });

  const makeClient = () => {
    const client = newClient();
    clients.push(client);
    return client;
  };

  it("holds one fetch for three mounted providers and shows the same models in each", async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    const views = [makeClient(), makeClient(), makeClient()].map((client) =>
      renderHook(() => useRunningModels(), { wrapper: tabWrapper(client) }),
    );
    await settle();
    expect(fetchMock).toHaveBeenCalledTimes(1);

    await sse.push('{"running_models":["model-a"]}');
    for (const view of views) {
      await waitFor(() => expect(view.result.current.runningModels.has(trustedWireModelId("model-a"))).toBe(true));
    }
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it("refetches the catalog in every tab for a normal frame flagged as required", async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    listModelsApiModelsGet.mockResolvedValue(modelsResult(["model-a"]));
    const views = [makeClient(), makeClient()].map((client) =>
      renderHook(() => useModels(), { wrapper: tabWrapper(client) }),
    );
    for (const view of views) await waitFor(() => expect(view.result.current.hasReceivedData).toBe(true));
    await settle();
    listModelsApiModelsGet.mockClear();
    listModelsApiModelsGet.mockResolvedValue(modelsResult(["model-a", "model-b"]));

    await sse.push('{"running_models":[],"catalog_refresh_required":true}');

    for (const view of views) {
      await waitFor(() => expect(view.result.current.availableModels.map((model) => model.id)).toHaveLength(2));
    }
    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(2);
  });

  it("converges a late tab's catalog without an extra refetch in the existing tab", async () => {
    const sse = controllableSse();
    fetchMock.mockResolvedValueOnce(sse.response());
    const clientA = makeClient();
    const clientB = makeClient();

    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-a"]));
    const viewA = renderHook(() => useModels(), { wrapper: tabWrapper(clientA) });
    await waitFor(() => expect(viewA.result.current.hasReceivedData).toBe(true));
    await sse.push('{"running_models":[],"catalog_refresh_required":false}');

    // Tab B starts its catalog fetch (held), but is not connected to the stream yet.
    let releaseStale!: () => void;
    listModelsApiModelsGet.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          releaseStale = () => resolve(modelsResult(["model-a"]));
        }),
    );
    // Same catalog query key, observed without a Provider so B is not connected yet.
    const viewB = renderHook(
      () =>
        useQuery({
          queryKey: CACHE_KEYS.MODELS,
          queryFn: async () => (await listModelsApiModelsGet()).data.models.map((model: ModelResponse) => model.id),
        }),
      {
        wrapper: ({ children }: { children: ReactNode }) =>
          createElement(QueryClientProvider, { client: clientB }, children),
      },
    );
    await waitFor(() => expect(listModelsApiModelsGet).toHaveBeenCalledTimes(2));

    // Only A hears that the catalog changed.
    listModelsApiModelsGet.mockResolvedValueOnce(modelsResult(["model-a", "model-b"]));
    await sse.push('{"running_models":[],"catalog_refresh_required":true}');
    await waitFor(() => expect(viewA.result.current.availableModels).toHaveLength(2));
    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(3);

    // B connects afterwards; its stale first response arrives after joining.
    listModelsApiModelsGet.mockResolvedValue(modelsResult(["model-a", "model-b"]));
    render(createElement(QueryClientProvider, { client: clientB }, createElement(RunningModelsProvider, null)));
    await settle();
    await act(async () => {
      releaseStale();
      await new Promise((resolve) => setTimeout(resolve, 30));
    });

    await waitFor(() => expect(viewB.result.current.data).toEqual(["model-a", "model-b"]));
    expect(listModelsApiModelsGet).toHaveBeenCalledTimes(4);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

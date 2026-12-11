import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import * as apiSdk from "@/types/api/sdk.gen";
import type { ListModelsResponse, ModelResponse } from "@/types/api/types.gen";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { useModels } from "./useModels";

type ApiQueryOptions = {
  queryKey: readonly unknown[];
  queryFn: (signal: AbortSignal) => Promise<unknown>;
  enabled?: boolean;
  staleTime?: number;
  gcTime?: number;
  failurePolicy: unknown;
  authRecoveryPolicy: unknown;
};

const { listModelsApiModelsGet } = vi.hoisted(() => ({ listModelsApiModelsGet: vi.fn() }));
const apiQueryConfigs = vi.hoisted((): ApiQueryOptions[] => []);

vi.mock("@/hooks/api/useApiQuery", async () => {
  const { useQuery } = await vi.importActual<typeof import("@tanstack/react-query")>("@tanstack/react-query");
  return {
    useApiQuery: (options: ApiQueryOptions) => {
      apiQueryConfigs.push(options);
      return useQuery({
        queryKey: options.queryKey,
        queryFn: ({ signal }) => options.queryFn(signal),
        enabled: options.enabled,
        staleTime: options.staleTime,
        gcTime: options.gcTime,
        retry: false,
      });
    },
  };
});

const settingState = vi.hoisted<{
  setting: { default_model: string | null };
  isLoading: boolean;
  updateModelRuntimeSetting: ReturnType<typeof vi.fn>;
}>(() => {
  const defaultModel: string | null = null;
  return {
    setting: {
      default_model: defaultModel,
    },
    isLoading: false,
    updateModelRuntimeSetting: vi.fn(),
  };
});

const runningModelsState = vi.hoisted(() => ({
  runningModels: [],
}));

vi.mock("../useUserSetting", () => ({
  useUserSetting: () => ({
    setting: { settings: { model_runtime: { default_model: settingState.setting.default_model } } },
    isLoading: settingState.isLoading,
  }),
}));

vi.mock("@/hooks/useSettingMutations", () => ({
  useSettingMutations: () => ({
    updateModelRuntimeSetting: settingState.updateModelRuntimeSetting,
  }),
}));

vi.mock("./useRunningModels", () => ({
  useRunningModels: () => ({
    runningModels: runningModelsState.runningModels,
  }),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  listModelsApiModelsGet,
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

describe("useModels", () => {
  const createModelResponse = (id: string, name: string): ModelResponse => ({
    id: trustedWireModelId(id),
    name,
    created: 0,
    object: "model",
    owned_by: "test",
    canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${id}`),
  });
  const modelA = createModelResponse("model-a", "Model A");
  const modelB = createModelResponse("model-b", "Model B");
  const createModelsResponse = (models: ModelResponse[]) => ({
    data: { models, availability: "available" } satisfies ListModelsResponse,
    error: undefined,
    response: new Response(),
    request: new Request("http://test"),
  });
  type UseModelsResult = ReturnType<typeof useModels>;

  const waitForInitialFetch = async (result: { current: UseModelsResult }) => {
    await waitFor(() => expect(result.current.isLoadingModels).toBe(false));
  };

  const queryClients: QueryClient[] = [];
  const createQueryClient = () => {
    const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    queryClients.push(queryClient);
    return queryClient;
  };
  const createWrapper = (queryClient: QueryClient) => {
    return ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );
  };
  const renderModels = (queryClient = createQueryClient()) =>
    renderHook(() => useModels(), { wrapper: createWrapper(queryClient) });

  beforeEach(() => {
    settingState.setting.default_model = null;
    settingState.isLoading = false;
    settingState.updateModelRuntimeSetting.mockReset();
    listModelsApiModelsGet.mockReset();
    apiQueryConfigs.length = 0;
  });

  afterEach(() => {
    for (const queryClient of queryClients.splice(0)) {
      queryClient.clear();
    }
  });

  it("shares the model resource between consumers and forwards the query AbortSignal", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA]));
    const queryClient = createQueryClient();

    const first = renderModels(queryClient);
    const second = renderModels(queryClient);

    await waitForInitialFetch(first.result);
    await waitForInitialFetch(second.result);

    expect(vi.mocked(apiSdk.listModelsApiModelsGet)).toHaveBeenCalledOnce();
    expect(vi.mocked(apiSdk.listModelsApiModelsGet)).toHaveBeenCalledWith({
      client: {},
      signal: expect.any(AbortSignal),
    });
    expect(first.result.current.availableModels).toEqual([modelA]);
    expect(second.result.current.availableModels).toEqual([modelA]);
  });

  it("excludes decision-only models from chat candidates and never selects them", async () => {
    const decisionModel: ModelResponse = {
      ...createModelResponse("decision-a", "Decision A"),
      capabilities: { decision_output: "supported" },
    };
    const unknownModel: ModelResponse = {
      ...createModelResponse("unknown-a", "Unknown A"),
      capabilities: { decision_output: "unknown" },
    };
    settingState.setting.default_model = "decision-a";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(
      createModelsResponse([decisionModel, unknownModel, modelA]),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);

    await waitFor(() => expect(result.current.selectedModel).toBe("unknown-a"));
    expect(result.current.availableModels).toEqual([unknownModel, modelA]);
  });

  it("exposes exactly the decision-only models for the Decision action", async () => {
    const decisionModel: ModelResponse = {
      ...createModelResponse("decision-a", "Decision A"),
      capabilities: { decision_output: "supported" },
    };
    const unknownModel: ModelResponse = {
      ...createModelResponse("unknown-a", "Unknown A"),
      capabilities: { decision_output: "unknown" },
    };
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(
      createModelsResponse([decisionModel, unknownModel, modelA]),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);

    expect(result.current.decisionModels).toEqual([decisionModel]);
  });

  it("does not persist selection when persist is false", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([]));

    const { result } = renderModels();
    await waitForInitialFetch(result);

    act(() => {
      void result.current.selectModel(trustedWireModelId("model-b"), { persist: false });
    });

    await waitFor(() => expect(result.current.selectedModel).toBe("model-b"));
    expect(settingState.updateModelRuntimeSetting).not.toHaveBeenCalled();
  });

  it("persists selection by updating default model", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result } = renderModels();
    await waitForInitialFetch(result);

    act(() => {
      void result.current.selectModel(trustedWireModelId("model-b"));
    });

    await waitFor(() =>
      expect(settingState.updateModelRuntimeSetting).toHaveBeenCalledWith({ default_model: "model-b" }),
    );
  });

  it("prefers default model on successful fetch", async () => {
    settingState.setting.default_model = "model-b";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result } = renderModels();

    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-b");
    expect(result.current.availableModels).toEqual([modelA, modelB]);
  });

  it("loads the catalog while settings are pending and waits to resolve the initial model", async () => {
    settingState.isLoading = true;
    let resolveCatalog: ((response: ReturnType<typeof createModelsResponse>) => void) | undefined;
    listModelsApiModelsGet.mockImplementation(() => new Promise((resolve) => (resolveCatalog = resolve)));

    const { result, rerender } = renderModels();

    await waitFor(() => expect(apiSdk.listModelsApiModelsGet).toHaveBeenCalledOnce());
    expect(result.current.isLoadingModels).toBe(true);
    expect(result.current.selectedModel).toBeNull();

    await act(async () => {
      resolveCatalog?.(createModelsResponse([modelA, modelB]));
    });

    await waitFor(() => expect(result.current.availableModels).toEqual([modelA, modelB]));
    expect(result.current.isLoadingModels).toBe(true);
    expect(result.current.selectedModel).toBeNull();
    expect(settingState.updateModelRuntimeSetting).not.toHaveBeenCalled();

    settingState.setting.default_model = "model-b";
    settingState.isLoading = false;
    rerender();

    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-b");
  });

  it("keeps loading until a slow catalog arrives after settings", async () => {
    settingState.setting.default_model = "model-b";
    let resolveCatalog: ((response: ReturnType<typeof createModelsResponse>) => void) | undefined;
    listModelsApiModelsGet.mockImplementation(() => new Promise((resolve) => (resolveCatalog = resolve)));

    const { result } = renderModels();

    await waitFor(() => expect(apiSdk.listModelsApiModelsGet).toHaveBeenCalledOnce());
    expect(result.current.isLoadingModels).toBe(true);
    expect(result.current.selectedModel).toBeNull();

    await act(async () => {
      resolveCatalog?.(createModelsResponse([modelA, modelB]));
    });

    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-b");
    expect(settingState.updateModelRuntimeSetting).not.toHaveBeenCalled();
  });

  it("falls back to the first model when default_model is absent", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result, rerender } = renderModels();

    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-a");

    settingState.setting.default_model = "model-b";
    rerender();

    expect(result.current.selectedModel).toBe("model-a");
  });

  it("does not reassign selectedModel when default_model changes after initialization (cross-tab regression)", async () => {
    // Regression: tab A opens a conversation (selectedModel resolves during the initial
    // fetch). Tab B then selects a different model, which persists default_model and
    // broadcasts settings.changed. Tab A receives it, refetches its setting and
    // its model list, but must keep using the model it already had selected instead of
    // silently switching the in-progress conversation to tab B's choice.
    settingState.setting.default_model = "model-a";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result } = renderModels();
    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-a");

    // Simulate tab B's selection arriving via settings.changed -> setting refetch -> refreshModels.
    settingState.setting.default_model = "model-b";
    act(() => {
      result.current.refreshModels();
    });

    await waitFor(() => expect(vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length).toBeGreaterThanOrEqual(2));
    await waitForInitialFetch(result);

    expect(result.current.selectedModel).toBe("model-a");
  });

  it("does not refetch or toggle isLoadingModels when default_model changes without an explicit refreshModels call (cross-tab flicker regression)", async () => {
    // Regression: tab A has an established selection. Tab B changes default_model, which
    // arrives at tab A purely as a setting re-render (no refreshModels call). This must
    // not trigger a re-fetch of the model list or a loading-state flip, since that causes
    // the model selector to flicker through a placeholder/disabled state even though
    // selectedModel itself never changes.
    settingState.setting.default_model = "model-a";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result, rerender } = renderModels();
    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-a");

    // Let any in-flight initial fetch(es) fully settle before capturing the baseline call
    // count, so the assertion below isolates the effect of the default_model change from
    // incidental mount-time fetch scheduling in this test environment.
    await waitFor(() => {
      const callsSoFar = vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length;
      return new Promise<void>((resolve, reject) => {
        setTimeout(() => {
          if (vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length === callsSoFar) {
            resolve();
          } else {
            reject(new Error("still fetching"));
          }
        }, 0);
      });
    });
    const callsAfterInitialFetch = vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length;
    const loadingStates: boolean[] = [result.current.isLoadingModels];

    settingState.setting.default_model = "model-b";
    rerender();
    loadingStates.push(result.current.isLoadingModels);

    await new Promise<void>((resolve) => setTimeout(resolve, 0));
    loadingStates.push(result.current.isLoadingModels);

    expect(vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length).toBe(callsAfterInitialFetch);
    expect(loadingStates.every((isLoading) => isLoading === false)).toBe(true);
    expect(result.current.selectedModel).toBe("model-a");
  });

  it("exposes an empty model list and notifies on fetch error instead of fabricating fallback models", async () => {
    // Regression: a failed model fetch must surface an honest error state (empty list +
    // notification). It must not invent placeholder models (e.g. gpt-3.5-turbo/gpt-4)
    // that do not exist on the backend, and it must not derive a selection from them.
    vi.spyOn(console, "error").mockImplementation(() => {});
    settingState.setting.default_model = "gpt-4";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockRejectedValue(new Error("fail"));

    const { result } = renderModels();

    await waitForInitialFetch(result);

    expect(result.current.availableModels).toEqual([]);
    expect(result.current.selectedModel).toBeNull();
    expect(apiQueryConfigs[0]).toEqual(
      expect.objectContaining({
        queryKey: CACHE_KEYS.MODELS,
        staleTime: CACHE_CONFIG.MODELS.staleTime,
        gcTime: CACHE_CONFIG.MODELS.gcTime,
        failurePolicy: {
          kind: "notify",
          source: "api",
          operationMessage: "error.externalApi.modelLoadError",
          dedupeScope: "models-load",
        },
        authRecoveryPolicy: { mode: "authenticated-only" },
      }),
    );
  });

  it("refreshModels triggers API fetch", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA]));

    const { result } = renderModels();

    await waitForInitialFetch(result);
    const initialCalls = vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length;

    act(() => {
      result.current.refreshModels();
    });

    await waitFor(() =>
      expect(vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length).toBeGreaterThan(initialCalls),
    );
  });

  it("keeps a selection applied after fetch (e.g. by URL sync) when re-fetching, even though it does not match default_model and is not models[0]", async () => {
    // Regression: a shared model list ordering (or a stale persisted default) must not
    // clobber a selection already resolved by the caller (e.g. useChatUrlSync's URL model
    // sync) once that selection is confirmed present in the list.
    settingState.setting.default_model = "model-a";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result } = renderModels();
    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-a");

    act(() => {
      void result.current.selectModel(trustedWireModelId("model-b"), { persist: false });
    });
    await waitFor(() => expect(result.current.selectedModel).toBe("model-b"));

    act(() => {
      result.current.refreshModels();
    });
    await waitFor(() => expect(vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length).toBeGreaterThanOrEqual(2));
    await waitForInitialFetch(result);

    expect(result.current.selectedModel).toBe("model-b");
  });

  it("keeps a temporary URL selection visible without overwriting default_model on setting refresh", async () => {
    settingState.setting.default_model = "model-a";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result, rerender } = renderModels();
    await waitForInitialFetch(result);
    expect(result.current.selectedModel).toBe("model-a");

    act(() => {
      void result.current.selectModel(trustedWireModelId("model-b"), { persist: false });
    });
    await waitFor(() => expect(result.current.selectedModel).toBe("model-b"));

    rerender();
    act(() => {
      result.current.refreshModels();
    });
    await waitFor(() => expect(vi.mocked(apiSdk.listModelsApiModelsGet).mock.calls.length).toBeGreaterThanOrEqual(2));

    expect(result.current.selectedModel).toBe("model-b");
    expect(settingState.updateModelRuntimeSetting).not.toHaveBeenCalled();
  });

  it("falls back to the first model when the current model is no longer available", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA, modelB]));

    const { result } = renderModels();
    await waitForInitialFetch(result);

    act(() => {
      void result.current.selectModel(trustedWireModelId("model-b"), { persist: false });
    });
    await waitFor(() => expect(result.current.selectedModel).toBe("model-b"));

    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(createModelsResponse([modelA]));
    act(() => {
      result.current.refreshModels();
    });

    await waitFor(() => expect(result.current.selectedModel).toBe("model-a"));
  });
});

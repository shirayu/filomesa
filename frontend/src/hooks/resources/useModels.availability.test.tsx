import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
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
    setting: settingState.setting,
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
  listModelsApiModelsGet: vi.fn(),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: {},
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

describe("useModels availability projection", () => {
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

  const createModelsResponseWith = (overrides: Partial<ListModelsResponse>) => ({
    data: { models: [], availability: "available", ...overrides } satisfies ListModelsResponse,
    error: undefined,
    response: new Response(),
    request: new Request("http://test"),
  });

  beforeEach(() => {
    settingState.setting.default_model = null;
    settingState.isLoading = false;
    settingState.updateModelRuntimeSetting.mockReset();
    vi.mocked(apiSdk.listModelsApiModelsGet).mockReset();
    apiQueryConfigs.length = 0;
  });

  afterEach(() => {
    for (const queryClient of queryClients.splice(0)) {
      queryClient.clear();
    }
  });

  it("reports fresh success with availability and no query error", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(
      createModelsResponseWith({ models: [modelA], availability: "available", partial_errors: [] }),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);

    expect(result.current.availableModels).toEqual([modelA]);
    expect(result.current.availability).toBe("available");
    expect(result.current.partialErrors).toEqual([]);
    expect(result.current.queryError).toBeNull();
    expect(result.current.hasReceivedData).toBe(true);
  });

  it("reports partial-failure with models present", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(
      createModelsResponseWith({
        models: [modelA],
        availability: "partial-failure",
        partial_errors: ["provider-b unreachable"],
      }),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);

    expect(result.current.availableModels).toEqual([modelA]);
    expect(result.current.availability).toBe("partial-failure");
    expect(result.current.partialErrors).toEqual(["provider-b unreachable"]);
  });

  it("reports partial-failure with an empty model list", async () => {
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(
      createModelsResponseWith({
        models: [],
        availability: "partial-failure",
        partial_errors: ["provider-a unreachable", "provider-b unreachable"],
      }),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);

    expect(result.current.availableModels).toEqual([]);
    expect(result.current.availability).toBe("partial-failure");
    expect(result.current.partialErrors).toHaveLength(2);
  });

  it("reports an initial HTTP error with no stale data", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(apiSdk.listModelsApiModelsGet).mockRejectedValue(new Error("network down"));

    const { result } = renderModels();
    await waitForInitialFetch(result);

    expect(result.current.hasReceivedData).toBe(false);
    expect(result.current.availableModels).toEqual([]);
    expect(result.current.availability).toBeNull();
    expect(result.current.queryError).not.toBeNull();
  });

  it("keeps stale models and availability across a refetch error (models present)", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValueOnce(
      createModelsResponseWith({ models: [modelA, modelB], availability: "available", partial_errors: [] }),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);
    expect(result.current.availableModels).toEqual([modelA, modelB]);
    expect(result.current.queryError).toBeNull();

    vi.mocked(apiSdk.listModelsApiModelsGet).mockRejectedValueOnce(new Error("refetch failed"));
    act(() => {
      result.current.refreshModels();
    });

    await waitFor(() => expect(result.current.queryError).not.toBeNull());
    // Stale data and its availability must survive the refetch error instead of being
    // discarded, since query data and query error are independent attributes.
    expect(result.current.availableModels).toEqual([modelA, modelB]);
    expect(result.current.availability).toBe("available");
    expect(result.current.hasReceivedData).toBe(true);
  });

  it("keeps stale partial-failure state and its models across a refetch error", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValueOnce(
      createModelsResponseWith({
        models: [modelA],
        availability: "partial-failure",
        partial_errors: ["provider-b unreachable"],
      }),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);
    expect(result.current.availability).toBe("partial-failure");

    vi.mocked(apiSdk.listModelsApiModelsGet).mockRejectedValueOnce(new Error("refetch failed"));
    act(() => {
      result.current.refreshModels();
    });

    await waitFor(() => expect(result.current.queryError).not.toBeNull());

    // The UI layers a stale-refetch warning on top of the still-held partial-failure warning;
    // both the original availability and the stale models must remain visible here.
    expect(result.current.availableModels).toEqual([modelA]);
    expect(result.current.availability).toBe("partial-failure");
    expect(result.current.partialErrors).toEqual(["provider-b unreachable"]);
    expect(result.current.hasReceivedData).toBe(true);
  });

  it("excludes embeddings models from chat candidates without rewriting a saved default pointing at one", async () => {
    const embeddingModel: ModelResponse = {
      ...createModelResponse("embed-a", "Embed A"),
      capabilities: { embeddings: "supported" },
    };
    const unsupportedModel: ModelResponse = {
      ...createModelResponse("unsupported-a", "Unsupported A"),
      capabilities: { embeddings: "unsupported" },
    };
    const unknownModel: ModelResponse = {
      ...createModelResponse("unknown-a", "Unknown A"),
      capabilities: { embeddings: "unknown" },
    };
    settingState.setting.default_model = "embed-a";
    vi.mocked(apiSdk.listModelsApiModelsGet).mockResolvedValue(
      createModelsResponseWith({ models: [embeddingModel, unsupportedModel, unknownModel, modelA] }),
    );

    const { result } = renderModels();
    await waitForInitialFetch(result);

    await waitFor(() => expect(result.current.selectedModel).toBe("unsupported-a"));
    expect(result.current.availableModels).toEqual([unsupportedModel, unknownModel, modelA]);
    expect(result.current.decisionModels).toEqual([]);
    expect(settingState.updateModelRuntimeSetting).not.toHaveBeenCalled();
  });
});

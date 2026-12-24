import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import { useLatestRef } from "@/hooks/useLatestRef";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { apiClient } from "@/lib/api-client";
import { listModelsApiModelsGet } from "@/types/api/sdk.gen";
import type { ModelAvailability, ModelResponse } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import { isDecisionOnlyModel, isEmbeddingsModel } from "@/utils/modelCapabilityPresentation";
import { useUserSetting } from "../useUserSetting";
import { useRunningModels } from "./useRunningModels";

export type SelectModelOptions = {
  persist?: boolean;
};

type ModelsQueryData = {
  models: ModelResponse[];
  availability: ModelAvailability | null;
  partialErrors: readonly string[];
};

// Keeps the current selection whenever it still exists in the model list. default_model is
// only consulted to pick an initial selection (no current selection, or the current selection
// disappeared from the list, e.g. after a model was removed). This intentionally excludes
// picking up default_model changes made from another tab once a selection is established. This
// preserves the current tab's established choice instead of silently replacing it remotely.
function resolveSelectedModel(
  models: ModelResponse[],
  defaultModel: string | null | undefined,
  currentSelectedModel: WireModelId | null,
): WireModelId | null {
  const currentSelectionExists =
    currentSelectedModel !== null && models.some((model) => model.id === currentSelectedModel);
  if (currentSelectionExists) {
    return currentSelectedModel;
  }

  const matchedDefaultModel = defaultModel ? models.find((model) => model.id === defaultModel)?.id : undefined;
  if (matchedDefaultModel) {
    return matchedDefaultModel;
  }

  // A user without a saved default, or with a default that disappeared from the
  // provider catalog, should still have an immediately usable model selection.
  return models[0]?.id ?? null;
}

export const useModels = () => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const [selectedModel, setSelectedModel] = useState<WireModelId | null>(null);

  // Get default model from user setting
  const { setting, isLoading: isSettingLoading } = useUserSetting();
  const { updateModelRuntimeSetting } = useSettingMutations();

  // Tracks the latest default_model without making fetchModels re-run when another tab
  // changes it. default_model is only read at the moment a fetch actually happens (initial
  // fetch, or an explicit refreshModels() call), never as a trigger for a new fetch. This keeps
  // setting synchronization from causing an unnecessary loading-state flicker.
  const latestDefaultModelRef = useLatestRef(setting?.settings?.model_runtime?.default_model);

  // Get running models via SSE
  const { runningModels } = useRunningModels();

  const modelsQuery = useApiQuery<ModelsQueryData>({
    failurePolicy: {
      kind: "notify",
      source: "api",
      operationMessage: t("error.externalApi.modelLoadError"),
      dedupeScope: "models-load",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: CACHE_KEYS.MODELS,
    queryFn: async (signal) => {
      const response = await listModelsApiModelsGet({
        client: apiClient,
        signal,
      });
      return {
        models: response.data?.models ?? [],
        availability: response.data?.availability ?? null,
        partialErrors: response.data?.partial_errors ?? [],
      };
    },
    enabled: true,
    staleTime: CACHE_CONFIG.MODELS.staleTime,
    gcTime: CACHE_CONFIG.MODELS.gcTime,
  });

  const selectModel = useCallback(
    async (modelId: WireModelId, options?: SelectModelOptions) => {
      setSelectedModel(modelId);
      if (options?.persist === false) {
        return;
      }

      // Automatically set as default when model is selected
      try {
        await updateModelRuntimeSetting({ default_model: modelId });
      } catch (error) {
        console.error("Failed to set default model:", error);
      }
    },
    [updateModelRuntimeSetting],
  );

  const selectDefaultModel = useCallback((models: ModelResponse[], defaultModel: string | null | undefined) => {
    setSelectedModel((currentSelectedModel) => resolveSelectedModel(models, defaultModel, currentSelectedModel));
  }, []);

  // Query data and query error are independent attributes: a refetch error must not discard
  // already-held models/availability/partialErrors (stale-data + refetch-error keeps showing the
  // stale catalog with a non-blocking warning layered on top by the UI projection).
  const hasReceivedData = modelsQuery.data !== undefined;
  // Decision-only and embeddings models never produce chat text, so chat consumers must not see them.
  // Saved default/recent selections pointing at them are left untouched and resolve through the
  // existing "not in the list" path.
  const catalogModels = modelsQuery.data?.models;
  const availableModels = useMemo(
    () => (catalogModels ?? []).filter((model) => !isDecisionOnlyModel(model) && !isEmbeddingsModel(model)),
    [catalogModels],
  );
  // Decision models are the complement of the chat candidates and only the Decision action consumes them.
  const decisionModels = useMemo(() => (catalogModels ?? []).filter(isDecisionOnlyModel), [catalogModels]);
  const availability = modelsQuery.data?.availability ?? null;
  const partialErrors = modelsQuery.data?.partialErrors ?? [];
  const queryError = modelsQuery.isError ? modelsQuery.error : null;
  const isLoadingModels = isSettingLoading || (modelsQuery.isFetching && !hasReceivedData);

  useEffect(() => {
    if (isSettingLoading || modelsQuery.data === undefined) {
      return;
    }
    // biome-ignore lint/nursery/useReactCompiler: initializes the shared model selection store once the catalog has loaded
    selectDefaultModel(availableModels, latestDefaultModelRef.current);
  }, [isSettingLoading, modelsQuery.data, availableModels, selectDefaultModel, latestDefaultModelRef]);

  const refreshModels = useCallback(() => {
    if (isSettingLoading) {
      return;
    }
    void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.MODELS });
  }, [isSettingLoading, queryClient]);

  return useMemo(
    () => ({
      availableModels,
      decisionModels,
      selectedModel,
      isLoadingModels,
      selectModel,
      runningModels,
      refreshModels,
      availability,
      partialErrors,
      queryError,
      hasReceivedData,
    }),
    [
      availableModels,
      decisionModels,
      selectedModel,
      isLoadingModels,
      selectModel,
      runningModels,
      refreshModels,
      availability,
      partialErrors,
      queryError,
      hasReceivedData,
    ],
  );
};

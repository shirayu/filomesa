import {
  createContext,
  createElement,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from "react";
import { apiClient } from "@/lib/api-client";
import { listModelCatalogApiModelsCatalogGet } from "@/types/api/sdk.gen";
import type {
  ModelAnnotationMergeCandidate,
  ModelCatalog,
  ModelCatalogItem,
  ModelCatalogPartialError,
  ModelLabelDefinition,
  ModelLabelGroupDefinition,
} from "@/types/api/types.gen";
import type { ModelAnnotationKey, ModelLabelId, ModelMatchKey } from "@/types/semantic-types.gen";

export type ModelCatalogViewItem = {
  canonicalModelKey: ModelAnnotationKey;
  modelMatchKey: ModelMatchKey;
  displayName: string;
  available: boolean;
  annotation: ModelCatalogItem["annotation"];
  labels: ModelLabelDefinition[];
  providerAppearances: NonNullable<ModelCatalogItem["provider_appearances"]>;
  providerNames: string[];
  source: ModelCatalogItem;
};

export type ModelCatalogViewModel = {
  items: ModelCatalogViewItem[];
  labelDefinitions: ModelLabelDefinition[];
  labelGroupDefinitions: ModelLabelGroupDefinition[];
  partialErrors: ModelCatalogPartialError[];
  annotationMergeCandidates: ModelAnnotationMergeCandidate[];
};

const EMPTY_CATALOG: ModelCatalog = {
  items: [],
  label_definitions: [],
  label_group_definitions: [],
  label_usage_counts: [],
  partial_errors: [],
  annotation_merge_candidates: [],
};

export function buildModelCatalogViewModel(catalog: ModelCatalog): ModelCatalogViewModel {
  const labelDefinitions = catalog.label_definitions ?? [];
  const labelGroupDefinitions = catalog.label_group_definitions ?? [];
  const labelsById = new Map<ModelLabelId, ModelLabelDefinition>(
    labelDefinitions.map((definition) => [definition.label_id, definition]),
  );

  return {
    items: catalog.items.map((item) => ({
      canonicalModelKey: item.canonical_model_key,
      modelMatchKey: item.model_match_key,
      displayName: item.display_name,
      available: item.available,
      annotation: item.annotation,
      labels: (item.annotation?.label_ids ?? [])
        .map((labelId) => labelsById.get(labelId))
        .filter((definition): definition is ModelLabelDefinition => definition !== undefined),
      providerAppearances: item.provider_appearances ?? [],
      providerNames: Array.from(
        new Set(
          (item.provider_appearances ?? []).map((appearance) => appearance.provider_name ?? appearance.provider_id),
        ),
      ),
      source: item,
    })),
    labelDefinitions,
    labelGroupDefinitions,
    partialErrors: catalog.partial_errors ?? [],
    annotationMergeCandidates: catalog.annotation_merge_candidates ?? [],
  };
}

type ModelCatalogContextValue = {
  catalog: ModelCatalog;
  viewModel: ModelCatalogViewModel;
  isLoading: boolean;
  error: unknown;
  refreshCatalog: () => Promise<void>;
};

const ModelCatalogContext = createContext<ModelCatalogContextValue | null>(null);

const useModelCatalogState = (): ModelCatalogContextValue => {
  const [catalog, setCatalog] = useState<ModelCatalog>(EMPTY_CATALOG);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<unknown>(null);

  const refreshCatalog = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const response = await listModelCatalogApiModelsCatalogGet({ client: apiClient });
      setCatalog(response.data ?? EMPTY_CATALOG);
    } catch (caught) {
      setError(caught);
      setCatalog(EMPTY_CATALOG);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: starts an asynchronous load on mount, which sets its loading state before awaiting
    void refreshCatalog();
  }, [refreshCatalog]);

  const viewModel = useMemo(() => buildModelCatalogViewModel(catalog), [catalog]);

  return {
    catalog,
    viewModel,
    isLoading,
    error,
    refreshCatalog,
  };
};

export const ModelCatalogProvider = ({ children }: { children: ReactNode }) => {
  const value = useModelCatalogState();
  return createElement(ModelCatalogContext.Provider, { value }, children);
};

export const useModelCatalog = (): ModelCatalogContextValue => {
  const value = useContext(ModelCatalogContext);
  if (!value) {
    throw new Error("useModelCatalog must be used within ModelCatalogProvider");
  }
  return value;
};

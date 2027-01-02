import { useMemo, useState } from "react";
import type { ModelCatalogViewItem } from "@/features/models/hooks/useModelCatalog";
import type { ModelLabelDefinition } from "@/types/api/types.gen";
import type { ModelLabelId } from "@/types/semantic-types.gen";

export const MODEL_LIBRARY_ANNOTATION_FILTERS = ["all", "annotated", "unannotated"] as const;
export type ModelLibraryAnnotationFilter = (typeof MODEL_LIBRARY_ANNOTATION_FILTERS)[number];
export const MODEL_LIBRARY_SORT_KEYS = [
  "name",
  "provider",
  "favorite",
  "size",
  "context",
  "capabilities",
  "family",
] as const;
export type ModelLibrarySortKey = (typeof MODEL_LIBRARY_SORT_KEYS)[number];

export type ModelLibraryFilters = {
  query: string;
  labelId: ModelLabelId | "all";
  provider: string;
  annotation: ModelLibraryAnnotationFilter;
  sort: ModelLibrarySortKey;
};

const DEFAULT_FILTERS: ModelLibraryFilters = {
  query: "",
  labelId: "all",
  provider: "all",
  annotation: "all",
  sort: "name",
};

const itemMatchesQuery = (item: ModelCatalogViewItem, query: string): boolean => {
  if (!query) return true;
  const haystack = [
    item.displayName,
    item.canonicalModelKey,
    item.modelMatchKey,
    item.annotation?.alias ?? "",
    item.annotation?.notes ?? "",
    ...item.providerNames,
    ...(item.source.provider_appearances ?? []).map((appearance) => appearance.provider_local_id),
    ...(item.source.provider_appearances ?? []).map((appearance) => appearance.model_family ?? ""),
  ]
    .join(" ")
    .toLowerCase();
  return haystack.includes(query);
};

const itemMatchesFilters = (item: ModelCatalogViewItem, filters: ModelLibraryFilters): boolean => {
  const hasSelectedLabel = filters.labelId === "all" || item.labels.some((label) => label.label_id === filters.labelId);
  const hasSelectedProvider = filters.provider === "all" || item.providerNames.includes(filters.provider);
  const matchesAnnotation =
    filters.annotation === "all" ||
    (filters.annotation === "annotated" ? item.annotation !== null : item.annotation === null);

  return (
    itemMatchesQuery(item, filters.query.trim().toLowerCase()) &&
    hasSelectedLabel &&
    hasSelectedProvider &&
    matchesAnnotation
  );
};

const sortValue = (item: ModelCatalogViewItem, sort: ModelLibrarySortKey): string | number | null => {
  if (sort === "provider") return item.providerNames[0] ?? "";
  if (sort === "favorite") return item.annotation?.favorite === true ? 0 : 1;
  if (sort === "size") return item.source.file_size_bytes ?? null;
  if (sort === "context") return item.source.context_window_tokens ?? null;
  if (sort === "family") return item.source.model_family?.toLowerCase() ?? null;
  if (sort === "capabilities") {
    const capabilityValues = [
      item.source.capabilities?.image_input,
      item.source.capabilities?.audio_input,
      item.source.capabilities?.image_output,
      item.source.capabilities?.audio_output,
    ];
    return capabilityValues.reduce(
      (rank, support) => rank * 3 + (support === "supported" ? 0 : support === "unsupported" ? 2 : 1),
      0,
    );
  }
  return item.displayName.toLowerCase();
};

const compareSortValues = (left: string | number | null, right: string | number | null): number => {
  if (left === null) return right === null ? 0 : 1;
  if (right === null) return -1;
  if (typeof left === "number" && typeof right === "number") return left - right;
  return String(left).localeCompare(String(right));
};

export function buildModelLibraryItems(
  items: ModelCatalogViewItem[],
  filters: ModelLibraryFilters,
): ModelCatalogViewItem[] {
  return items
    .filter((item) => itemMatchesFilters(item, filters))
    .sort((left, right) => {
      const leftValue = sortValue(left, filters.sort);
      const rightValue = sortValue(right, filters.sort);
      return compareSortValues(leftValue, rightValue) || left.displayName.localeCompare(right.displayName);
    });
}

export function buildProviderOptions(items: ModelCatalogViewItem[]): string[] {
  return Array.from(new Set(items.flatMap((item) => item.providerNames))).sort();
}

export function buildLabelUsageMap(labelDefinitions: ModelLabelDefinition[], items: ModelCatalogViewItem[]) {
  const usage = new Map<ModelLabelId, number>(labelDefinitions.map((label) => [label.label_id, 0]));
  for (const item of items) {
    for (const labelId of item.annotation?.label_ids ?? []) {
      usage.set(labelId, (usage.get(labelId) ?? 0) + 1);
    }
  }
  return usage;
}

export function useModelLibraryView(items: ModelCatalogViewItem[], labelDefinitions: ModelLabelDefinition[]) {
  const [filters, setFilters] = useState<ModelLibraryFilters>(DEFAULT_FILTERS);
  const visibleItems = useMemo(() => buildModelLibraryItems(items, filters), [items, filters]);
  const providerOptions = useMemo(() => buildProviderOptions(items), [items]);
  const labelUsage = useMemo(() => buildLabelUsageMap(labelDefinitions, items), [items, labelDefinitions]);

  return {
    filters,
    setFilters,
    visibleItems,
    providerOptions,
    labelUsage,
  };
}

import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";

export const matchesModelTransferFilter = (item: ModelCatalogViewItem, filter: string): boolean => {
  const normalizedFilter = filter.trim().toLowerCase();
  if (!normalizedFilter) return true;
  return (
    item.displayName.toLowerCase().includes(normalizedFilter) ||
    item.canonicalModelKey.toLowerCase().includes(normalizedFilter) ||
    item.providerNames.some((providerName) => providerName.toLowerCase().includes(normalizedFilter))
  );
};

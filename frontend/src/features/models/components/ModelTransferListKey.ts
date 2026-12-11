import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";

export const getModelTransferListKey = (
  sourceKey: ModelAnnotationKey | null,
  targetFilter: string,
  items: readonly ModelCatalogViewItem[],
) =>
  [sourceKey ?? "", targetFilter, ...items.map((item) => `${item.canonicalModelKey}:${item.displayName}`)].join(
    "\u0000",
  );

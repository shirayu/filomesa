import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewModel } from "../hooks/useModelCatalog";

export type ModelTransferInitialSelection = {
  initialSourceKey?: ModelAnnotationKey | null;
  initialTargetKey?: ModelAnnotationKey | null;
};

export type ModelTransferPanelProps = {
  viewModel: ModelCatalogViewModel;
  initialSelection?: ModelTransferInitialSelection;
  isLoading: boolean;
  error: unknown;
  mode: "copy" | "orphans";
  refreshCatalog: () => Promise<void>;
  onCopyAnnotationsRequest?: (source: ModelAnnotationKey, target?: ModelAnnotationKey) => void;
};

import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import { useModelCatalog } from "../hooks/useModelCatalog";
import { ModelTransferPanel } from "./ModelTransferPanel";

type ModelTransferPanelContainerProps = {
  mode: "copy" | "orphans";
  initialSourceKey?: ModelAnnotationKey | null;
  initialTargetKey?: ModelAnnotationKey | null;
  onCopyAnnotationsRequest?: (source: ModelAnnotationKey, target?: ModelAnnotationKey) => void;
};

export const ModelTransferPanelContainerContent = ({
  mode,
  initialSourceKey,
  initialTargetKey,
  onCopyAnnotationsRequest,
}: ModelTransferPanelContainerProps) => {
  const { viewModel, isLoading, error, refreshCatalog } = useModelCatalog();

  return (
    <ModelTransferPanel
      viewModel={viewModel}
      isLoading={isLoading}
      error={error}
      refreshCatalog={refreshCatalog}
      mode={mode}
      initialSelection={{ initialSourceKey, initialTargetKey }}
      onCopyAnnotationsRequest={onCopyAnnotationsRequest}
    />
  );
};

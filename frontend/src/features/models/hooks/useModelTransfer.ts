import { useCallback, useState } from "react";
import { apiClient } from "@/lib/api-client";
import { copyModelAnnotationApiModelsAnnotationsCopyPost } from "@/types/api/sdk.gen";
import type { ModelAnnotationCopyRequest, ModelAnnotationCopyResult } from "@/types/api/types.gen";

export const useModelTransfer = () => {
  const [isCopying, setIsCopying] = useState(false);
  const [error, setError] = useState<unknown>(null);

  const copyAnnotations = useCallback(
    async (body: ModelAnnotationCopyRequest): Promise<ModelAnnotationCopyResult | null> => {
      setIsCopying(true);
      setError(null);
      try {
        const response = await copyModelAnnotationApiModelsAnnotationsCopyPost({
          body,
          client: apiClient,
        });
        return response.data ?? null;
      } catch (caught) {
        setError(caught);
        throw caught;
      } finally {
        setIsCopying(false);
      }
    },
    [],
  );

  return {
    copyAnnotations,
    isCopying,
    error,
  };
};

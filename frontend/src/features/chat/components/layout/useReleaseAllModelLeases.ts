import { useCallback, useState } from "react";
import type { WireModelId } from "@/types/semantic-types.gen";

export const useReleaseAllModelLeases = (
  selectedModel: WireModelId | null,
  releaseAllModelLeases: (modelId: WireModelId) => Promise<"released" | "conflict" | "failed">,
) => {
  const [targetModelId, setTargetModelId] = useState<WireModelId | null>(null);
  const [loading, setLoading] = useState(false);
  const [conflict, setConflict] = useState(false);
  const request = useCallback(() => {
    if (selectedModel !== null) {
      setTargetModelId(selectedModel);
      setConflict(false);
    }
  }, [selectedModel]);
  const confirm = useCallback(async () => {
    if (targetModelId === null || loading) return;
    setLoading(true);
    const result = await releaseAllModelLeases(targetModelId);
    setLoading(false);
    if (result === "released") {
      setTargetModelId(null);
      setConflict(false);
    } else {
      setConflict(result === "conflict");
    }
  }, [loading, releaseAllModelLeases, targetModelId]);
  const close = useCallback(() => {
    setTargetModelId(null);
    setConflict(false);
  }, []);
  return { targetModelId, loading, conflict, request, confirm, close };
};

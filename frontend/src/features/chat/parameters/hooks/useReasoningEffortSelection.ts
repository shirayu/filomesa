import { useCallback, useEffect, useMemo, useState } from "react";
import { REASONING_EFFORT_VALUES, type ReasoningEffort } from "@/types/api/contracts.gen";
import type { ModelCapabilities } from "@/types/api/types.gen";

export type ReasoningEffortSelection = {
  override: ReasoningEffort | null;
  setOverride: (value: ReasoningEffort | null) => void;
  isSupported: boolean;
  disabledReason: "model-unselected" | "unsupported" | "unknown" | null;
};

export const useReasoningEffortSelection = (
  selectedModel: string | null,
  capabilities: ModelCapabilities | undefined,
): ReasoningEffortSelection => {
  const [override, setOverride] = useState<ReasoningEffort | null>(null);
  const support = capabilities?.reasoning;
  const isSupported = selectedModel !== null && support === "supported";
  const disabledReason = useMemo<ReasoningEffortSelection["disabledReason"]>(() => {
    if (selectedModel === null) return "model-unselected";
    if (support === "unsupported") return "unsupported";
    if (support !== "supported") return "unknown";
    return null;
  }, [selectedModel, support]);

  useEffect(() => {
    if (!isSupported) setOverride(null);
  }, [isSupported]);

  const setValidatedOverride = useCallback((value: ReasoningEffort | null) => {
    setOverride(value === null || REASONING_EFFORT_VALUES.includes(value) ? value : null);
  }, []);

  return { override, setOverride: setValidatedOverride, isSupported, disabledReason };
};

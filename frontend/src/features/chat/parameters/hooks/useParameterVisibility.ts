import { useMemo, useState } from "react";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { ChatParamKey, ChatParams, ParameterDefinition } from "@/types/chat";
import { getVisibilityKey } from "../parameterConfigs";

export interface ParameterVisibilityState {
  visibleParams: Record<string, boolean>;
  toggleParamVisibility: (paramKey: ChatParamKey) => void;
  resetVisibility: () => void;
  paramToReset: ChatParamKey | null;
  setParamToReset: (param: ChatParamKey | null) => void;
}

export const useParameterVisibility = (
  chatParams: ChatParams,
  parameterDefinitions: ParameterDefinition[],
): ParameterVisibilityState => {
  const initializeVisibility = useMemo(() => {
    const hasValue = (key: ChatParamKey): boolean => {
      const value = chatParams[key];
      return value !== undefined && value !== null;
    };

    const visibility: Record<string, boolean> = {};
    for (const param of parameterDefinitions) {
      const visibilityKey = getVisibilityKey(param.key);
      if (param.key === "max_completion_tokens") {
        visibility[visibilityKey] = hasValue("max_completion_tokens") || hasValue("max_tokens");
      } else {
        visibility[visibilityKey] = hasValue(param.key);
      }
    }
    return visibility;
  }, [chatParams, parameterDefinitions]);

  const [visibleParams, setVisibleParams] = useState(initializeVisibility);
  const [paramToReset, setParamToReset] = useState<ChatParamKey | null>(null);

  // Sync visibility with chatParams
  useAdjustStateOnChange(initializeVisibility, () => {
    setVisibleParams((current) => {
      const currentKeys = Object.keys(current);
      const nextKeys = Object.keys(initializeVisibility);
      if (currentKeys.length !== nextKeys.length) {
        return initializeVisibility;
      }
      for (const key of nextKeys) {
        if (current[key] !== initializeVisibility[key]) {
          return initializeVisibility;
        }
      }
      return current;
    });
  });

  const toggleParamVisibility = (paramKey: ChatParamKey) => {
    const visibilityKey = getVisibilityKey(paramKey);
    setVisibleParams((prev) => {
      const newValue = !prev[visibilityKey];

      if (!newValue) {
        setParamToReset(paramKey);
      }

      return { ...prev, [visibilityKey]: newValue };
    });
  };

  const resetVisibility = () => {
    const visibility: Record<string, boolean> = {};
    for (const param of parameterDefinitions) {
      const visibilityKey = getVisibilityKey(param.key);
      visibility[visibilityKey] = false;
    }
    setVisibleParams(visibility);
  };

  return {
    visibleParams,
    toggleParamVisibility,
    resetVisibility,
    paramToReset,
    setParamToReset,
  };
};

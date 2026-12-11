import { useEffect } from "react";
import type { ChatParamKey, ParameterDefinition } from "@/types/chat";

export interface ParameterResetState {
  executeReset: (
    paramToReset: ChatParamKey | null,
    parameterDefinitions: ParameterDefinition[],
    updateChatParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
  ) => void;
}

export const useParameterReset = (
  paramToReset: ChatParamKey | null,
  parameterDefinitions: ParameterDefinition[],
  updateChatParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
  clearParamToReset?: () => void,
): ParameterResetState => {
  useEffect(() => {
    if (paramToReset) {
      const paramDef = parameterDefinitions.find((p) => p.key === paramToReset);
      updateChatParam(paramToReset, undefined);

      if (paramDef?.resetKeys) {
        for (const resetKey of paramDef.resetKeys) {
          updateChatParam(resetKey, undefined);
        }
      }

      if (clearParamToReset) {
        clearParamToReset();
      }
    }
  }, [paramToReset, parameterDefinitions, updateChatParam, clearParamToReset]);

  const executeReset = (
    resetParam: ChatParamKey | null,
    definitions: ParameterDefinition[],
    updateParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
  ) => {
    if (resetParam) {
      const paramDef = definitions.find((p) => p.key === resetParam);
      updateParam(resetParam, undefined);

      if (paramDef?.resetKeys) {
        for (const resetKey of paramDef.resetKeys) {
          updateParam(resetKey, undefined);
        }
      }
    }
  };

  return {
    executeReset,
  };
};

import { useCallback } from "react";
import type { ChatParamKey, ChatParams, ParameterDefinition } from "@/types/chat";
import type { BooleanParameterConfig, NumberParameterConfig, TextareaParameterConfig } from "../inputs/ParameterInput";
import { getVisibilityKey } from "../parameterConfigs";

type ParameterConfig = NumberParameterConfig | BooleanParameterConfig | TextareaParameterConfig;

export interface ParameterConfigFactoryState {
  createParameterConfig: (
    paramDef: ParameterDefinition,
    chatParams: ChatParams,
    visibleParams: Record<string, boolean>,
    toggleParamVisibility: (paramKey: ChatParamKey) => void,
    updateChatParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
  ) => ParameterConfig | null;
}

const getNumberParamValue = (paramDef: ParameterDefinition, chatParams: ChatParams): number | undefined => {
  if (paramDef.key === "max_completion_tokens") {
    return chatParams.max_completion_tokens ?? chatParams.max_tokens ?? undefined;
  }
  const value = chatParams[paramDef.key];
  return typeof value === "number" ? value : undefined;
};

const getTextareaParamValue = (paramDef: ParameterDefinition, chatParams: ChatParams): string => {
  const value = chatParams[paramDef.key];
  if (typeof value === "object" && value !== null) {
    return JSON.stringify(value, null, 2);
  }
  return typeof value === "string" ? value : "";
};

const createTextareaChangeHandler = (
  paramDef: ParameterDefinition,
  updateChatParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
) => {
  return (value: string) => {
    if (value.trim() === "") {
      updateChatParam(paramDef.key, undefined);
      return;
    }

    try {
      const parsed = JSON.parse(value);
      updateChatParam(paramDef.key, parsed);
    } catch {
      // Keep the text value for continued editing even if invalid JSON
    }
  };
};

const createNumberConfig = (
  baseConfig: {
    key: string;
    labelKey: string;
    descriptionKey: string;
    visible: boolean;
    onToggleVisibility: () => void;
  },
  paramDef: ParameterDefinition,
  chatParams: ChatParams,
  updateChatParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
): NumberParameterConfig => ({
  ...baseConfig,
  type: "number" as const,
  value: getNumberParamValue(paramDef, chatParams),
  onChange: (value: number | undefined) => updateChatParam(paramDef.key, value),
  min: paramDef.min,
  max: paramDef.max,
  step: paramDef.step,
  defaultValue: typeof paramDef.defaultValue === "number" ? paramDef.defaultValue : undefined,
  placeholder: paramDef.placeholder?.(),
});

const createBooleanConfig = (
  baseConfig: {
    key: string;
    labelKey: string;
    descriptionKey: string;
    visible: boolean;
    onToggleVisibility: () => void;
  },
  paramDef: ParameterDefinition,
  chatParams: ChatParams,
  updateChatParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
): BooleanParameterConfig => ({
  ...baseConfig,
  type: "boolean" as const,
  value: (() => {
    const value = chatParams[paramDef.key];
    return typeof value === "boolean" ? value : undefined;
  })(),
  onChange: (value: boolean) => updateChatParam(paramDef.key, value),
  defaultValue: typeof paramDef.defaultValue === "boolean" ? paramDef.defaultValue : undefined,
});

const createTextareaConfig = (
  baseConfig: {
    key: string;
    labelKey: string;
    descriptionKey: string;
    visible: boolean;
    onToggleVisibility: () => void;
  },
  paramDef: ParameterDefinition,
  chatParams: ChatParams,
  updateChatParam: (key: ChatParamKey, value: number | boolean | undefined | Record<string, number> | string) => void,
): TextareaParameterConfig => ({
  ...baseConfig,
  type: "textarea" as const,
  value: getTextareaParamValue(paramDef, chatParams),
  onChange: createTextareaChangeHandler(paramDef, updateChatParam),
  placeholder: paramDef.placeholder?.(),
});

export const useParameterConfigFactory = (): ParameterConfigFactoryState => {
  const createParameterConfig = useCallback(
    (
      paramDef: ParameterDefinition,
      chatParams: ChatParams,
      visibleParams: Record<string, boolean>,
      toggleParamVisibility: (paramKey: ChatParamKey) => void,
      updateChatParam: (
        key: ChatParamKey,
        value: number | boolean | undefined | Record<string, number> | string,
      ) => void,
    ): ParameterConfig | null => {
      const shouldShow = !paramDef.dependsOn || (paramDef.dependsOn === "logprobs" && chatParams.logprobs);
      if (!shouldShow) {
        return null;
      }

      const visibilityKey = getVisibilityKey(paramDef.key);
      const baseConfig = {
        key: paramDef.key,
        labelKey: paramDef.key,
        descriptionKey: `${paramDef.description()} (${paramDef.label()})`,
        visible: visibleParams[visibilityKey],
        onToggleVisibility: () => toggleParamVisibility(paramDef.key),
      };

      switch (paramDef.type) {
        case "number":
          return createNumberConfig(baseConfig, paramDef, chatParams, updateChatParam);
        case "boolean":
          return createBooleanConfig(baseConfig, paramDef, chatParams, updateChatParam);
        case "textarea":
          return createTextareaConfig(baseConfig, paramDef, chatParams, updateChatParam);
        default:
          return null;
      }
    },
    [],
  );

  return {
    createParameterConfig,
  };
};

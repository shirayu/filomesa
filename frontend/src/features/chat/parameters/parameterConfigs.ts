import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { CHAT_PARAM_CONSTRAINTS } from "@/types/api/contracts.gen";
import type { ChatParamKey, ParameterDefinition } from "@/types/chat";
import { CHAT_PARAM_FORM_HINTS } from "./chatParamFormHints";

export const useParameterDefinitions = (): ParameterDefinition[] => {
  const { t } = useTranslation();

  return useMemo(() => {
    return [
      {
        key: "temperature",
        type: "number",
        label: () => t("chat.parameters.temperature"),
        description: () => t("chat.parameters.temperatureDescription"),
        min: CHAT_PARAM_CONSTRAINTS.temperature.min,
        max: CHAT_PARAM_CONSTRAINTS.temperature.max,
        step: CHAT_PARAM_FORM_HINTS.temperature.step,
        defaultValue: CHAT_PARAM_FORM_HINTS.temperature.defaultValue,
      },
      {
        key: "max_completion_tokens",
        type: "number",
        label: () => t("chat.parameters.maxCompletionTokens"),
        description: () => t("chat.parameters.maxCompletionTokensDescription"),
        min: CHAT_PARAM_CONSTRAINTS.max_completion_tokens.min,
        max: CHAT_PARAM_FORM_HINTS.max_completion_tokens.inputMax,
        step: CHAT_PARAM_FORM_HINTS.max_completion_tokens.step,
        defaultValue: CHAT_PARAM_FORM_HINTS.max_completion_tokens.defaultValue,
        resetKeys: ["max_tokens"],
      },
      {
        key: "top_p",
        type: "number",
        label: () => t("chat.parameters.topP"),
        description: () => t("chat.parameters.topPDescription"),
        min: CHAT_PARAM_CONSTRAINTS.top_p.min,
        max: CHAT_PARAM_CONSTRAINTS.top_p.max,
        step: CHAT_PARAM_FORM_HINTS.top_p.step,
        defaultValue: CHAT_PARAM_FORM_HINTS.top_p.defaultValue,
      },
      {
        key: "frequency_penalty",
        type: "number",
        label: () => t("chat.parameters.frequencyPenalty"),
        description: () => t("chat.parameters.frequencyPenaltyDescription"),
        min: CHAT_PARAM_CONSTRAINTS.frequency_penalty.min,
        max: CHAT_PARAM_CONSTRAINTS.frequency_penalty.max,
        step: CHAT_PARAM_FORM_HINTS.frequency_penalty.step,
        defaultValue: CHAT_PARAM_FORM_HINTS.frequency_penalty.defaultValue,
      },
      {
        key: "presence_penalty",
        type: "number",
        label: () => t("chat.parameters.presencePenalty"),
        description: () => t("chat.parameters.presencePenaltyDescription"),
        min: CHAT_PARAM_CONSTRAINTS.presence_penalty.min,
        max: CHAT_PARAM_CONSTRAINTS.presence_penalty.max,
        step: CHAT_PARAM_FORM_HINTS.presence_penalty.step,
        defaultValue: CHAT_PARAM_FORM_HINTS.presence_penalty.defaultValue,
      },
      {
        key: "n",
        type: "number",
        label: () => t("chat.parameters.n"),
        description: () => t("chat.parameters.nDescription"),
        min: CHAT_PARAM_CONSTRAINTS.n.min,
        max: CHAT_PARAM_FORM_HINTS.n.inputMax,
        step: CHAT_PARAM_FORM_HINTS.n.step,
        defaultValue: CHAT_PARAM_FORM_HINTS.n.defaultValue,
      },
      {
        key: "seed",
        type: "number",
        label: () => t("chat.parameters.seed"),
        description: () => t("chat.parameters.seedDescription"),
        placeholder: () => t("chat.parameters.seedPlaceholder"),
      },
      {
        key: "logit_bias",
        type: "textarea",
        label: () => t("chat.parameters.logitBias"),
        description: () => t("chat.parameters.logitBiasDescription"),
        placeholder: () => t("chat.parameters.logitBiasPlaceholder"),
      },
      {
        key: "logprobs",
        type: "boolean",
        label: () => t("chat.parameters.logprobs"),
        description: () => t("chat.parameters.logprobsDescription"),
        defaultValue: CHAT_PARAM_FORM_HINTS.logprobs.defaultValue,
        resetKeys: ["top_logprobs"],
      },
      {
        key: "top_logprobs",
        type: "number",
        label: () => t("chat.parameters.topLogprobs"),
        description: () => t("chat.parameters.topLogprobsDescription"),
        min: CHAT_PARAM_CONSTRAINTS.top_logprobs.min,
        max: CHAT_PARAM_CONSTRAINTS.top_logprobs.max,
        step: CHAT_PARAM_FORM_HINTS.top_logprobs.step,
        defaultValue: CHAT_PARAM_FORM_HINTS.top_logprobs.defaultValue,
        dependsOn: "logprobs",
      },
    ] satisfies ParameterDefinition[];
  }, [t]);
};

export const getVisibilityKey = (paramKey: ChatParamKey): string => {
  switch (paramKey) {
    case "max_completion_tokens":
      return "maxCompletionTokens";
    case "top_p":
      return "topP";
    case "frequency_penalty":
      return "frequencyPenalty";
    case "presence_penalty":
      return "presencePenalty";
    case "logit_bias":
      return "logitBias";
    case "top_logprobs":
      return "topLogprobs";
    default:
      return paramKey;
  }
};

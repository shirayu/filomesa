import { useMemo } from "react";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { useUserSetting } from "@/hooks/useUserSetting";
import type { ModelCapabilities, ModelResponse } from "@/types/api/types.gen";
import {
  type ChatGenerationParametersState,
  useChatGenerationParameters,
} from "../generation/useChatGenerationParameters";
import {
  type StructuredOutputSelection,
  useStructuredOutputSelection,
} from "../structuredOutput/useStructuredOutputSelection";
import { useChatParams } from "./useChatParams";
import { type ReasoningEffortSelection, useReasoningEffortSelection } from "./useReasoningEffortSelection";

export const useReasoningEffortChatParams = (
  availableModels: ModelResponse[],
  selectedModel: string | null,
  sessionScopeKey: ChatBoundaryKey,
): {
  chatParams: ReturnType<typeof useChatParams>["chatParams"];
  workingPromptConfig: ReturnType<typeof useChatParams>["workingPromptConfig"];
  modelCapabilities: ModelCapabilities | undefined;
  reasoningEffortSelection: ReasoningEffortSelection;
  setting: ReturnType<typeof useUserSetting>["setting"];
  generationParameters: ChatGenerationParametersState;
  structuredOutput: StructuredOutputSelection;
} => {
  const { setting } = useUserSetting();
  const currentModel = availableModels.find((model) => model.id === selectedModel);
  const modelCapabilities = currentModel?.capabilities;
  const reasoningEffortSelection = useReasoningEffortSelection(selectedModel, modelCapabilities);
  const { chatParams: baseChatParams, workingPromptConfig: baseWorkingPromptConfig } = useChatParams(
    setting.settings.chat.reasoning_effort_default,
  );
  const generationParameters = useChatGenerationParameters(availableModels, selectedModel, sessionScopeKey);
  const structuredOutput = useStructuredOutputSelection(sessionScopeKey);
  const structuredResponseFormat =
    structuredOutput.resolution.status === "ok" ? structuredOutput.resolution.responseFormat : null;
  const workingPromptConfig = useMemo(() => {
    const config = { ...(baseWorkingPromptConfig ?? {}) };
    if (generationParameters.historyMessageCount === null) delete config.history_message_count;
    else config.history_message_count = generationParameters.historyMessageCount;
    return Object.keys(config).length > 0 ? config : null;
  }, [baseWorkingPromptConfig, generationParameters.historyMessageCount]);
  const chatParams = useMemo(
    () => ({
      ...baseChatParams,
      ...generationParameters.effectiveBase,
      ...(reasoningEffortSelection.override === null ? {} : { reasoning_effort: reasoningEffortSelection.override }),
      ...(structuredResponseFormat === null ? {} : { response_format: structuredResponseFormat }),
    }),
    [baseChatParams, generationParameters.effectiveBase, reasoningEffortSelection.override, structuredResponseFormat],
  );

  return {
    chatParams,
    workingPromptConfig,
    modelCapabilities,
    reasoningEffortSelection,
    setting,
    generationParameters,
    structuredOutput,
  };
};

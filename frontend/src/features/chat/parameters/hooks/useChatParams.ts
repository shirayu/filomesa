import { useMemo, useState } from "react";
import type { UserReasoningEffort } from "@/types/api/contracts.gen";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParamKey, ChatParams } from "@/types/chat";

/**
 * Minimal chat parameter state used after moving to workflow-based controls.
 * No persisted profile state or template editor behavior.
 */
export const useChatParams = (reasoningEffortDefault?: UserReasoningEffort | null) => {
  const [storedChatParams, setChatParams] = useState<ChatParams>({});
  const chatParams = useMemo(
    () =>
      reasoningEffortDefault === null || reasoningEffortDefault === undefined
        ? storedChatParams
        : { ...storedChatParams, reasoning_effort: reasoningEffortDefault },
    [reasoningEffortDefault, storedChatParams],
  );
  const [workingPromptConfig] = useState<ChatPromptConfig | null>(null);

  const updateChatParam = <K extends ChatParamKey>(key: K, value: ChatParams[K] | undefined) => {
    setChatParams((prev: ChatParams) => {
      const next = { ...prev };
      if (value === undefined) {
        delete next[key];
      } else {
        next[key] = value;
      }
      return next;
    });
  };

  const resetChatParams = () => {
    setChatParams({});
  };

  return {
    chatParams,
    updateChatParam,
    resetChatParams,
    isDirty: false,
    workingPromptConfig,
  };
};

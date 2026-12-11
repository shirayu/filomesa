import { useCallback } from "react";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import type { ChatParameterKey } from "@/types/api/types.gen";

/**
 * Persists pinned generation parameter order and the conversation history quick-control
 * visibility via the chat_parameter_view setting region. Values, provider defaults, and
 * session overrides stay composer-owned runtime state.
 */
export const useChatParameterPin = () => {
  const { updateChatSetting } = useSettingMutations();

  return useCallback(
    async (pinnedParameters: ChatParameterKey[], historyRangePinned: boolean) => {
      await updateChatSetting({
        chat_parameter_view: { pinned_parameters: pinnedParameters, history_range_pinned: historyRangePinned },
      });
    },
    [updateChatSetting],
  );
};

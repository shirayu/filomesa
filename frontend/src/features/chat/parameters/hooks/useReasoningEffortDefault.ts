import { useCallback } from "react";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import type { UserReasoningEffort } from "@/types/api/contracts.gen";

export const useReasoningEffortDefault = () => {
  const { updateChatSetting } = useSettingMutations();

  return useCallback(
    async (value: UserReasoningEffort | null) => {
      await updateChatSetting({ reasoning_effort_default: value });
    },
    [updateChatSetting],
  );
};

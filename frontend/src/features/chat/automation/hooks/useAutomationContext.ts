import { useQueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import type { UserResponse } from "@/types/api/types.gen";
import { useWorkflowManager } from "../useWorkflowManager";

export const useAutomationContext = () => {
  const queryClient = useQueryClient();
  const user = queryClient.getQueryData<UserResponse | null>(CACHE_KEYS.AUTH_USER);
  const workflowManager = useWorkflowManager(user?.id ?? null);
  return { workflowManager };
};

import type { QueryClient } from "@tanstack/react-query";
import { CACHE_CONFIG, CACHE_KEYS } from "@/constants/cache";
import { apiClient } from "@/lib/api-client";
import { getUserSettingsApiUsersMeSettingsGet } from "@/types/api";
import type { UserSettingResponse } from "@/types/api/types.gen";

export const loadUserSettingSnapshot = (queryClient: QueryClient): Promise<UserSettingResponse | null> =>
  queryClient.fetchQuery({
    queryKey: CACHE_KEYS.USER_SETTINGS,
    queryFn: async ({ signal }) => {
      const response = await getUserSettingsApiUsersMeSettingsGet({ client: apiClient, signal });
      return response.data ?? null;
    },
    staleTime: CACHE_CONFIG.USER_SETTINGS.staleTime,
    gcTime: CACHE_CONFIG.USER_SETTINGS.gcTime,
  });

import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { apiClient } from "@/lib/api-client";
import { getStatusApiStatusGet } from "@/types/api/sdk.gen";
import type { StatusResponse } from "@/types/api/types.gen";

export const useSystemStatus = () => {
  const { t } = useTranslation();
  const [systemStatus, setSystemStatus] = useState<StatusResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await getStatusApiStatusGet({ client: apiClient });
      setSystemStatus(response.data || null);
    } catch (err) {
      setError(t("admin.dashboard.messages.failedToFetchStatus"));
      console.error("Error fetching system status:", err);
    } finally {
      setIsLoading(false);
    }
  }, [t]);

  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: starts an asynchronous load on mount, which sets its loading state before awaiting
    void refresh();
  }, [refresh]);

  return { systemStatus, isLoading, error, refresh };
};

import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { apiClient } from "@/lib/api-client";
import { getVersionInfoApiAdminVersionInfoGet } from "@/types/api/sdk.gen";
import type { VersionInfoResponse } from "@/types/api/types.gen";

export const useVersionInfo = () => {
  const { t } = useTranslation();
  const [versionInfo, setVersionInfo] = useState<VersionInfoResponse | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setIsLoading(true);
      setError(null);
      const response = await getVersionInfoApiAdminVersionInfoGet({ client: apiClient });
      setVersionInfo(response.data || null);
    } catch (err) {
      setError(t("admin.dashboard.versionInfo.loadError"));
      console.error("Error fetching version info:", err);
    } finally {
      setIsLoading(false);
    }
  }, [t]);

  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: starts an asynchronous load on mount, which sets its loading state before awaiting
    void refresh();
  }, [refresh]);

  return { versionInfo, isLoading, error, refresh };
};

import { useTranslation } from "react-i18next";
import { PageState } from "@/components/layout/body";
import type { VersionInfoResponse } from "@/types/api/types.gen";
import { ReleaseUpdateNotice } from "./ReleaseUpdateNotice";

interface ReleaseUpdateDetailsProps {
  error: string | null;
  isLoading: boolean;
  versionInfo: VersionInfoResponse | null;
}

export const ReleaseUpdateDetails = ({ error, isLoading, versionInfo }: ReleaseUpdateDetailsProps) => {
  const { t } = useTranslation();

  if (error) {
    return <PageState variant="error">{error}</PageState>;
  }

  if (isLoading) {
    return <PageState variant="loading">{t("common.states.loading")}</PageState>;
  }

  if (!versionInfo) {
    return <PageState variant="empty">{t("admin.dashboard.versionInfo.unavailable")}</PageState>;
  }

  return (
    <div role="status">
      <ReleaseUpdateNotice releaseUpdate={versionInfo.release_update} />
    </div>
  );
};

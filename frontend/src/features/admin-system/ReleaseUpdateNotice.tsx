import { useTranslation } from "react-i18next";
import type { VersionInfoResponse } from "@/types/api/types.gen";

interface ReleaseUpdateNoticeProps {
  releaseUpdate: VersionInfoResponse["release_update"];
}

export const ReleaseUpdateNotice = ({ releaseUpdate }: ReleaseUpdateNoticeProps) => {
  const { t } = useTranslation();

  if (releaseUpdate.status === "update_available" && releaseUpdate.latest_stable_version && releaseUpdate.release_url) {
    return (
      <p className="mt-1 text-sm">
        {t("admin.dashboard.versionInfo.updateAvailable", { version: releaseUpdate.latest_stable_version })}{" "}
        <a className="underline" href={releaseUpdate.release_url} rel="noreferrer" target="_blank">
          {t("admin.dashboard.versionInfo.viewRelease")}
        </a>
      </p>
    );
  }
  if (releaseUpdate.status === "up_to_date") {
    return <p className="mt-1 text-sm text-muted-foreground">{t("admin.dashboard.versionInfo.upToDate")}</p>;
  }
  return (
    <p className="mt-1 text-sm text-muted-foreground">{t("admin.dashboard.versionInfo.releaseCheckUnavailable")}</p>
  );
};

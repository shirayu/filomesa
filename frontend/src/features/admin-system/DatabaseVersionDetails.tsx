import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import type { DatabaseInfo, MigrationHeadStatus } from "@/types/api/types.gen";

const migrationStatusLabel = (t: TFunction, status: MigrationHeadStatus): string => {
  switch (status) {
    case "current":
      return t("admin.dashboard.versionInfo.migrationStatus.current");
    case "unversioned":
      return t("admin.dashboard.versionInfo.migrationStatus.unversioned");
    case "known_older":
      return t("admin.dashboard.versionInfo.migrationStatus.known_older");
    case "unknown":
      return t("admin.dashboard.versionInfo.migrationStatus.unknown");
    case "multiple":
      return t("admin.dashboard.versionInfo.migrationStatus.multiple");
  }
};

interface DatabaseVersionDetailsProps {
  database: DatabaseInfo;
}

export const DatabaseVersionDetails = ({ database }: DatabaseVersionDetailsProps) => {
  const { t } = useTranslation();

  if (database.availability === "unavailable" || !database.migration) {
    return <p className="text-sm text-muted-foreground">{t("admin.dashboard.versionInfo.databaseUnavailable")}</p>;
  }

  const { migration } = database;
  const rows: [string, string][] = [
    [
      t("admin.dashboard.versionInfo.databaseEngineVersion"),
      database.engine_version ?? t("admin.dashboard.versionInfo.notAvailable"),
    ],
    [t("admin.dashboard.versionInfo.databaseMigrationStatus"), migrationStatusLabel(t, migration.status)],
    [
      t("admin.dashboard.versionInfo.databaseAppliedRevisions"),
      migration.current_revisions.join(", ") || t("admin.dashboard.versionInfo.notAvailable"),
    ],
    [t("admin.dashboard.versionInfo.databaseExpectedHead"), migration.expected_head],
  ];

  return (
    <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
      {rows.map(([label, value]) => (
        <div key={label} className="min-w-0">
          <dt className="text-sm text-muted-foreground">{label}</dt>
          <dd className="mt-1 break-all font-medium">{value}</dd>
        </div>
      ))}
    </dl>
  );
};

import { SettingsReadOnlyGroup, SettingsReadOnlyRow } from "@/components/layout/body";
import type { VisualCategory } from "@/constants/visual-categories";
import type { SystemSettingsResponse } from "@/types/api/types.gen";

interface DatabaseSettingsSectionProps {
  settings: SystemSettingsResponse;
  category: VisualCategory;
  t: (key: string) => string;
}

export function DatabaseSettingsSection({ settings, category, t }: DatabaseSettingsSectionProps) {
  return (
    <SettingsReadOnlyGroup title={t("settings.sections.database")} category={category}>
      <SettingsReadOnlyRow label={t("settings.fields.drivername")} value={settings.database.drivername} />
      <SettingsReadOnlyRow label={t("settings.fields.host")} value={settings.database.host ?? "-"} />
      <SettingsReadOnlyRow label={t("settings.fields.port")} value={settings.database.port ?? "-"} />
      <SettingsReadOnlyRow label={t("settings.fields.databaseName")} value={settings.database.database ?? "-"} />
    </SettingsReadOnlyGroup>
  );
}

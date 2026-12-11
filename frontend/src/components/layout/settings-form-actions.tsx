import { useTranslation } from "react-i18next";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { PAGE_LAYOUT } from "./layout-tokens";

type SettingsFormActionsState = {
  isDirty: boolean;
  isSaving: boolean;
  hasErrors: boolean;
};

type SettingsFormActionsActions = {
  onSave: () => void;
  onDiscard: () => void;
};

type SettingsFormActionsProps = SettingsFormActionsState & SettingsFormActionsActions;

export function SettingsFormActions({ isDirty, isSaving, hasErrors, onSave, onDiscard }: SettingsFormActionsProps) {
  const { t } = useTranslation();

  return (
    <div className={PAGE_LAYOUT.persistent.settingsActions}>
      {isDirty ? <Badge variant="destructive">{t("userSettings.dirty.unsaved")}</Badge> : null}
      <Button type="button" variant="outline" onClick={onDiscard} disabled={!isDirty || isSaving}>
        {t("userSettings.dirty.discard")}
      </Button>
      <Button type="button" onClick={onSave} disabled={!isDirty || isSaving || hasErrors}>
        {isSaving ? t("common.states.saving") : t("common.actions.save")}
      </Button>
    </div>
  );
}

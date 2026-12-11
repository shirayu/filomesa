import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultShown,
  settingsDirtyControlData,
  settingsDirtyLabelClassName,
} from "@/components/layout/body";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";

const DEFAULT_ENABLED = USER_SETTING_DEFAULTS.settings.chat.composer_text_draft_persistence_enabled;

type ComposerTextDraftSettingsProps = {
  enabled: boolean;
  onEnabledChange: (enabled: boolean) => void;
  dirty?: boolean;
  category: VisualCategory;
  t: (key: string) => string;
};

export function ComposerTextDraftSettings({
  enabled,
  onEnabledChange,
  dirty = false,
  category,
  t,
}: ComposerTextDraftSettingsProps) {
  return (
    <SettingsGroup title={t("userSettings.groups.draftPersistence")} category={category}>
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULT_ENABLED}
            currentValue={enabled}
            onReset={() => onEnabledChange(DEFAULT_ENABLED)}
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={dirty}
        label={
          <Label htmlFor="composer-text-draft-persistence" className={settingsDirtyLabelClassName(dirty)}>
            {t("userSettings.fields.composerTextDraftPersistenceEnabled")}
          </Label>
        }
        control={
          <Checkbox
            id="composer-text-draft-persistence"
            checked={enabled}
            onCheckedChange={(checked) => onEnabledChange(checked === true)}
            {...settingsDirtyControlData(dirty)}
          />
        }
      />
    </SettingsGroup>
  );
}

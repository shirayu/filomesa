import type { TFunction } from "i18next";
import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultShown,
  settingsDirtyControlData,
  settingsDirtyFieldClassName,
  settingsDirtyLabelClassName,
} from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";

const DEFAULT_THRESHOLD_BYTES = USER_SETTING_DEFAULTS.settings.attachments.long_text_paste_auto_attach_threshold_bytes;
// Auto-attach is enabled exactly when a threshold is stored, so the shipped default is enabled iff it has a threshold.
const DEFAULT_ENABLED = DEFAULT_THRESHOLD_BYTES !== null;

export type LongTextPasteSettingsValues = {
  enabled: boolean;
  thresholdInput: number;
};

type LongTextPasteSettingsProps = {
  settings: LongTextPasteSettingsValues;
  onSettingChange: <K extends keyof LongTextPasteSettingsValues>(key: K, value: LongTextPasteSettingsValues[K]) => void;
  validationError?: string;
  dirtyFields?: Record<string, boolean>;
  category: VisualCategory;
  t: TFunction;
};

export function LongTextPasteSettings({
  settings,
  onSettingChange,
  validationError,
  dirtyFields = {},
  category,
  t,
}: LongTextPasteSettingsProps) {
  return (
    <SettingsGroup title={t("userSettings.groups.attachments")} headingLevel="h3" category={category}>
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULT_ENABLED}
            currentValue={settings.enabled}
            onReset={() => onSettingChange("enabled", DEFAULT_ENABLED)}
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields.long_text_paste_auto_attach_enabled)}
        label={
          <Label htmlFor="long-text-paste-auto-attach">{t("userSettings.fields.longTextPasteAutoAttachEnabled")}</Label>
        }
        control={
          <Checkbox
            id="long-text-paste-auto-attach"
            checked={settings.enabled}
            onCheckedChange={(checked) => onSettingChange("enabled", checked === true)}
            className={settingsDirtyFieldClassName(Boolean(dirtyFields.long_text_paste_auto_attach_enabled))}
            {...settingsDirtyControlData(Boolean(dirtyFields.long_text_paste_auto_attach_enabled))}
          />
        }
      />
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULT_THRESHOLD_BYTES}
            currentValue={settings.thresholdInput}
            onReset={() => onSettingChange("thresholdInput", DEFAULT_THRESHOLD_BYTES ?? 0)}
          />,
        )}
        dirty={Boolean(dirtyFields.long_text_paste_auto_attach_threshold_input)}
        label={
          <Label
            htmlFor="long-text-paste-threshold"
            className={settingsDirtyLabelClassName(Boolean(dirtyFields.long_text_paste_auto_attach_threshold_input))}
          >
            {t("userSettings.fields.longTextPasteAutoAttachThresholdBytes")}
          </Label>
        }
        control={
          <Input
            id="long-text-paste-threshold"
            type="number"
            min={1}
            step={1}
            value={settings.thresholdInput}
            disabled={!settings.enabled}
            onChange={(event) => onSettingChange("thresholdInput", Number.parseInt(event.target.value, 10) || 0)}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields.long_text_paste_auto_attach_threshold_input),
              `${SURFACE_LAYOUT.settingsField.numericControl} ${validationError ? "border-destructive" : ""}`,
            )}
            {...settingsDirtyControlData(Boolean(dirtyFields.long_text_paste_auto_attach_threshold_input))}
          />
        }
        feedback={{ error: validationError }}
      />
    </SettingsGroup>
  );
}

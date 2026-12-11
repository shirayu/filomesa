import type { TFunction } from "i18next";
import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultNone,
  settingsDefaultShown,
  settingsDirtyControlData,
  settingsDirtyFieldClassName,
} from "@/components/layout/body";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UserSettingResponse } from "@/types/api/types.gen";

const DEFAULT_ENABLED = USER_SETTING_DEFAULTS.settings.attachments.client_image_resize_enabled;

interface ClientImageResizeSettingsProps {
  setting: Pick<UserSettingResponse, "client_image_resize_effective" | "client_image_resize_policy">;
  enabled: boolean;
  isDirty?: boolean;
  category: VisualCategory;
  onEnabledChange: (enabled: boolean) => void;
  t: TFunction;
}

export function ClientImageResizeSettings({
  setting,
  enabled,
  isDirty = false,
  category,
  onEnabledChange,
  t,
}: ClientImageResizeSettingsProps) {
  const isUserConfigurable = setting.client_image_resize_policy === "user_configurable";

  return (
    <SettingsGroup title={t("userSettings.groups.clientImageResize")} headingLevel="h3" category={category}>
      <SettingsFormRow
        defaultHint={
          isUserConfigurable
            ? settingsDefaultShown(
                <DefaultValueHint
                  defaultValue={DEFAULT_ENABLED}
                  currentValue={enabled}
                  onReset={() => onEnabledChange(DEFAULT_ENABLED)}
                />,
              )
            : settingsDefaultNone("derived")
        }
        layout={{ variant: "inline" }}
        dirty={isDirty}
        label={<Label htmlFor="client-image-resize">{t("userSettings.fields.clientImageResizeEnabled")}</Label>}
        control={
          <Checkbox
            id="client-image-resize"
            checked={isUserConfigurable ? enabled : setting.client_image_resize_effective}
            onCheckedChange={(checked) => {
              if (isUserConfigurable) onEnabledChange(checked === true);
            }}
            disabled={!isUserConfigurable}
            className={settingsDirtyFieldClassName(isDirty)}
            {...settingsDirtyControlData(isDirty)}
          />
        }
      />
    </SettingsGroup>
  );
}

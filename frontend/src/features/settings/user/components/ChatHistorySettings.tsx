import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultShown,
  settingsDirtyControlData,
  settingsDirtyFieldClassName,
  settingsDirtyLabelClassName,
} from "@/components/layout/body";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";

const DEFAULTS = USER_SETTING_DEFAULTS.settings.chat.session_display;

export type ChatHistorySettingsValues = {
  showSessionMessageCount: boolean;
  showSessionPreview: boolean;
};

type ChatHistorySettingsProps = {
  settings: ChatHistorySettingsValues;
  onSettingChange: <K extends keyof ChatHistorySettingsValues>(key: K, value: ChatHistorySettingsValues[K]) => void;
  category: VisualCategory;
  dirtyFields?: Record<string, boolean>;
  t: (key: string) => string;
};

export const ChatHistorySettings = ({
  settings,
  onSettingChange,
  dirtyFields = {},
  category,
  t,
}: ChatHistorySettingsProps) => {
  return (
    <SettingsGroup title={t("userSettings.groups.sessionList")} category={category}>
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULTS.show_session_message_count}
            currentValue={settings.showSessionMessageCount}
            onReset={() => onSettingChange("showSessionMessageCount", DEFAULTS.show_session_message_count)}
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields["session_display.show_session_message_count"])}
        label={
          <Label
            htmlFor="show-session-message-count"
            className={settingsDirtyLabelClassName(Boolean(dirtyFields["session_display.show_session_message_count"]))}
          >
            {t("userSettings.fields.showSessionMessageCount")}
          </Label>
        }
        control={
          <Checkbox
            id="show-session-message-count"
            checked={settings.showSessionMessageCount}
            onCheckedChange={(checked) => onSettingChange("showSessionMessageCount", checked === true)}
            className={settingsDirtyFieldClassName(Boolean(dirtyFields["session_display.show_session_message_count"]))}
            {...settingsDirtyControlData(Boolean(dirtyFields["session_display.show_session_message_count"]))}
          />
        }
      />

      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULTS.show_session_preview}
            currentValue={settings.showSessionPreview}
            onReset={() => onSettingChange("showSessionPreview", DEFAULTS.show_session_preview)}
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields["session_display.show_session_preview"])}
        label={
          <Label
            htmlFor="show-session-preview"
            className={settingsDirtyLabelClassName(Boolean(dirtyFields["session_display.show_session_preview"]))}
          >
            {t("userSettings.fields.showSessionPreview")}
          </Label>
        }
        control={
          <Checkbox
            id="show-session-preview"
            checked={settings.showSessionPreview}
            onCheckedChange={(checked) => onSettingChange("showSessionPreview", checked === true)}
            className={settingsDirtyFieldClassName(Boolean(dirtyFields["session_display.show_session_preview"]))}
            {...settingsDirtyControlData(Boolean(dirtyFields["session_display.show_session_preview"]))}
          />
        }
      />
    </SettingsGroup>
  );
};

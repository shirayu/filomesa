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

const DEFAULTS = USER_SETTING_DEFAULTS.settings.notifications.notification_settings;

export type NotificationSettingsValues = {
  show_success_toasts: boolean;
  show_info_toasts: boolean;
  record_success_history: boolean;
  record_info_history: boolean;
  workflow_notifications_enabled: boolean;
  save_error_context: boolean;
  history_max_items: number;
};

type NotificationSettingsFieldsProps = {
  settings: NotificationSettingsValues;
  onSettingChange: <K extends keyof NotificationSettingsValues>(key: K, value: NotificationSettingsValues[K]) => void;
  validationError?: string;
  dirtyFields?: Record<string, boolean>;
  category: VisualCategory;
  t: (key: string) => string;
};

export const NotificationSettingsFields = ({
  settings,
  onSettingChange,
  validationError,
  dirtyFields = {},
  category,
  t,
}: NotificationSettingsFieldsProps) => {
  return (
    <>
      <SettingsGroup title={t("userSettings.fields.notificationToastDisplay")} category={category}>
        <SettingsFormRow
          defaultHint={settingsDefaultShown(
            <DefaultValueHint
              defaultValue={DEFAULTS.show_success_toasts}
              currentValue={settings.show_success_toasts}
              onReset={() => onSettingChange("show_success_toasts", DEFAULTS.show_success_toasts)}
            />,
          )}
          layout={{ variant: "inline" }}
          dirty={Boolean(dirtyFields["notification_settings.show_success_toasts"])}
          label={<Label htmlFor="notification-show-success-toasts">{t("userSettings.fields.showSuccessToasts")}</Label>}
          control={
            <Checkbox
              id="notification-show-success-toasts"
              checked={settings.show_success_toasts}
              onCheckedChange={(checked) => onSettingChange("show_success_toasts", checked === true)}
              className={settingsDirtyFieldClassName(Boolean(dirtyFields["notification_settings.show_success_toasts"]))}
              {...settingsDirtyControlData(Boolean(dirtyFields["notification_settings.show_success_toasts"]))}
            />
          }
        />

        <SettingsFormRow
          defaultHint={settingsDefaultShown(
            <DefaultValueHint
              defaultValue={DEFAULTS.show_info_toasts}
              currentValue={settings.show_info_toasts}
              onReset={() => onSettingChange("show_info_toasts", DEFAULTS.show_info_toasts)}
            />,
          )}
          layout={{ variant: "inline" }}
          dirty={Boolean(dirtyFields["notification_settings.show_info_toasts"])}
          label={<Label htmlFor="notification-show-info-toasts">{t("userSettings.fields.showInfoToasts")}</Label>}
          control={
            <Checkbox
              id="notification-show-info-toasts"
              checked={settings.show_info_toasts}
              onCheckedChange={(checked) => onSettingChange("show_info_toasts", checked === true)}
              className={settingsDirtyFieldClassName(Boolean(dirtyFields["notification_settings.show_info_toasts"]))}
              {...settingsDirtyControlData(Boolean(dirtyFields["notification_settings.show_info_toasts"]))}
            />
          }
        />
      </SettingsGroup>

      <SettingsGroup title={t("userSettings.fields.notificationHistoryStorage")} category={category}>
        <SettingsFormRow
          defaultHint={settingsDefaultShown(
            <DefaultValueHint
              defaultValue={DEFAULTS.record_success_history}
              currentValue={settings.record_success_history}
              onReset={() => onSettingChange("record_success_history", DEFAULTS.record_success_history)}
            />,
          )}
          layout={{ variant: "inline" }}
          dirty={Boolean(dirtyFields["notification_settings.record_success_history"])}
          label={
            <Label htmlFor="notification-record-success-history">{t("userSettings.fields.recordSuccessHistory")}</Label>
          }
          control={
            <Checkbox
              id="notification-record-success-history"
              checked={settings.record_success_history}
              onCheckedChange={(checked) => onSettingChange("record_success_history", checked === true)}
              className={settingsDirtyFieldClassName(
                Boolean(dirtyFields["notification_settings.record_success_history"]),
              )}
              {...settingsDirtyControlData(Boolean(dirtyFields["notification_settings.record_success_history"]))}
            />
          }
        />

        <SettingsFormRow
          defaultHint={settingsDefaultShown(
            <DefaultValueHint
              defaultValue={DEFAULTS.record_info_history}
              currentValue={settings.record_info_history}
              onReset={() => onSettingChange("record_info_history", DEFAULTS.record_info_history)}
            />,
          )}
          layout={{ variant: "inline" }}
          dirty={Boolean(dirtyFields["notification_settings.record_info_history"])}
          label={<Label htmlFor="notification-record-info-history">{t("userSettings.fields.recordInfoHistory")}</Label>}
          control={
            <Checkbox
              id="notification-record-info-history"
              checked={settings.record_info_history}
              onCheckedChange={(checked) => onSettingChange("record_info_history", checked === true)}
              className={settingsDirtyFieldClassName(Boolean(dirtyFields["notification_settings.record_info_history"]))}
              {...settingsDirtyControlData(Boolean(dirtyFields["notification_settings.record_info_history"]))}
            />
          }
        />

        <SettingsFormRow
          defaultHint={settingsDefaultShown(
            <DefaultValueHint
              defaultValue={DEFAULTS.save_error_context}
              currentValue={settings.save_error_context}
              onReset={() => onSettingChange("save_error_context", DEFAULTS.save_error_context)}
            />,
          )}
          layout={{ variant: "inline" }}
          dirty={Boolean(dirtyFields["notification_settings.save_error_context"])}
          label={<Label htmlFor="notification-save-error-context">{t("userSettings.fields.saveErrorContext")}</Label>}
          control={
            <Checkbox
              id="notification-save-error-context"
              checked={settings.save_error_context}
              onCheckedChange={(checked) => onSettingChange("save_error_context", checked === true)}
              className={settingsDirtyFieldClassName(Boolean(dirtyFields["notification_settings.save_error_context"]))}
              {...settingsDirtyControlData(Boolean(dirtyFields["notification_settings.save_error_context"]))}
            />
          }
        />

        <SettingsFormRow
          defaultHint={settingsDefaultShown(
            <DefaultValueHint
              defaultValue={DEFAULTS.history_max_items}
              currentValue={settings.history_max_items}
              onReset={() => onSettingChange("history_max_items", DEFAULTS.history_max_items)}
            />,
          )}
          dirty={Boolean(dirtyFields["notification_settings.history_max_items"])}
          label={
            <Label
              htmlFor="notification-history-max-items"
              className={settingsDirtyLabelClassName(Boolean(dirtyFields["notification_settings.history_max_items"]))}
            >
              {t("userSettings.fields.notificationHistoryMaxItems")}
            </Label>
          }
          control={
            <Input
              id="notification-history-max-items"
              type="number"
              min={10}
              max={200}
              step={1}
              value={settings.history_max_items}
              onChange={(e) => onSettingChange("history_max_items", Number.parseInt(e.target.value, 10))}
              className={settingsDirtyFieldClassName(
                Boolean(dirtyFields["notification_settings.history_max_items"]),
                `${SURFACE_LAYOUT.settingsField.numericControl} ${validationError ? "border-destructive" : ""}`,
              )}
              {...settingsDirtyControlData(Boolean(dirtyFields["notification_settings.history_max_items"]))}
            />
          }
          feedback={{ error: validationError }}
        />
      </SettingsGroup>

      <SettingsGroup title={t("userSettings.fields.workflowNotificationSources")} category={category}>
        <SettingsFormRow
          defaultHint={settingsDefaultShown(
            <DefaultValueHint
              defaultValue={DEFAULTS.workflow_notifications_enabled}
              currentValue={settings.workflow_notifications_enabled}
              onReset={() => onSettingChange("workflow_notifications_enabled", DEFAULTS.workflow_notifications_enabled)}
            />,
          )}
          layout={{ variant: "inline" }}
          dirty={Boolean(dirtyFields["notification_settings.workflow_notifications_enabled"])}
          label={
            <Label htmlFor="notification-workflow-enabled">
              {t("userSettings.fields.workflowNotificationsEnabled")}
            </Label>
          }
          control={
            <Checkbox
              id="notification-workflow-enabled"
              checked={settings.workflow_notifications_enabled}
              onCheckedChange={(checked) => onSettingChange("workflow_notifications_enabled", checked === true)}
              className={settingsDirtyFieldClassName(
                Boolean(dirtyFields["notification_settings.workflow_notifications_enabled"]),
              )}
              {...settingsDirtyControlData(
                Boolean(dirtyFields["notification_settings.workflow_notifications_enabled"]),
              )}
            />
          }
        />
      </SettingsGroup>
    </>
  );
};

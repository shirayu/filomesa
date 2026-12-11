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

const DEFAULT_ENABLED = USER_SETTING_DEFAULTS.settings.chat.auto_save_workflow_execution_history_enabled;

type AutoSaveWorkflowExecutionHistorySettingsProps = {
  enabled: boolean;
  onEnabledChange: (enabled: boolean) => void;
  dirty?: boolean;
  category: VisualCategory;
  t: (key: string) => string;
};

export function AutoSaveWorkflowExecutionHistorySettings({
  enabled,
  onEnabledChange,
  dirty = false,
  category,
  t,
}: AutoSaveWorkflowExecutionHistorySettingsProps) {
  return (
    <SettingsGroup title={t("userSettings.groups.workflowExecutionHistory")} category={category}>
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
          <Label htmlFor="auto-save-workflow-execution-history" className={settingsDirtyLabelClassName(dirty)}>
            {t("userSettings.fields.autoSaveWorkflowExecutionHistoryEnabled")}
          </Label>
        }
        control={
          <Checkbox
            id="auto-save-workflow-execution-history"
            checked={enabled}
            onCheckedChange={(checked) => onEnabledChange(checked === true)}
            {...settingsDirtyControlData(dirty)}
          />
        }
      />
    </SettingsGroup>
  );
}

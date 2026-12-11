import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultShown,
  settingsDirtyControlData,
  settingsDirtyLabelClassName,
} from "@/components/layout/body";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import type { VisualCategory } from "@/constants/visual-categories";
import {
  USER_REASONING_EFFORT,
  USER_REASONING_EFFORT_VALUES,
  USER_SETTING_DEFAULTS,
  type UserReasoningEffort,
} from "@/types/api/contracts.gen";

const DEFAULT_EFFORT = USER_SETTING_DEFAULTS.settings.chat.reasoning_effort_default;

const REASONING_EFFORT_OPTIONS: readonly (UserReasoningEffort | null)[] = [null, ...USER_REASONING_EFFORT_VALUES];

const getReasoningEffortLabel = (value: UserReasoningEffort | null, t: (key: string) => string): string => {
  switch (value) {
    case null:
      return t("userSettings.fields.reasoningEffortDefaultOptions.default");
    case USER_REASONING_EFFORT.NONE:
      return t("userSettings.fields.reasoningEffortDefaultOptions.none");
    case USER_REASONING_EFFORT.LOW:
      return t("userSettings.fields.reasoningEffortDefaultOptions.low");
    case USER_REASONING_EFFORT.MEDIUM:
      return t("userSettings.fields.reasoningEffortDefaultOptions.medium");
    case USER_REASONING_EFFORT.HIGH:
      return t("userSettings.fields.reasoningEffortDefaultOptions.high");
    case USER_REASONING_EFFORT.MAX:
      return t("userSettings.fields.reasoningEffortDefaultOptions.max");
  }
};

export type ReasoningEffortSettingsValues = {
  reasoningEffortDefault: UserReasoningEffort | null;
};

type ReasoningEffortSettingsProps = {
  settings: ReasoningEffortSettingsValues;
  onSettingChange: <K extends keyof ReasoningEffortSettingsValues>(
    key: K,
    value: ReasoningEffortSettingsValues[K],
  ) => void;
  category: VisualCategory;
  dirtyFields?: Record<string, boolean>;
  t: (key: string) => string;
};

export const ReasoningEffortSettings = ({
  settings,
  onSettingChange,
  dirtyFields = {},
  category,
  t,
}: ReasoningEffortSettingsProps) => {
  const isDirty = Boolean(dirtyFields.reasoning_effort_default);
  const selectedValue = settings.reasoningEffortDefault ?? "";

  return (
    <SettingsGroup title={t("userSettings.groups.reasoningEffort")} category={category}>
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULT_EFFORT}
            currentValue={settings.reasoningEffortDefault}
            onReset={() => onSettingChange("reasoningEffortDefault", DEFAULT_EFFORT)}
            defaultLabel={getReasoningEffortLabel(DEFAULT_EFFORT, t)}
          />,
        )}
        dirty={isDirty}
        label={
          <Label className={settingsDirtyLabelClassName(isDirty)}>
            {t("userSettings.fields.reasoningEffortDefault")}
          </Label>
        }
        control={
          <RadioGroup
            value={selectedValue}
            aria-label={t("userSettings.fields.reasoningEffortDefault")}
            className="gap-3 sm:flex"
            onValueChange={(value) => {
              if (value === "") {
                onSettingChange("reasoningEffortDefault", null);
                return;
              }
              const effort = USER_REASONING_EFFORT_VALUES.find((candidate) => candidate === value);
              if (effort) onSettingChange("reasoningEffortDefault", effort);
            }}
          >
            {REASONING_EFFORT_OPTIONS.map((value) => {
              const optionValue = value ?? "";
              const optionKey = value ?? "default";
              const id = `reasoning-effort-default-${optionKey}`;
              return (
                <div key={optionKey} className="flex items-center gap-2">
                  <RadioGroupItem value={optionValue} id={id} {...settingsDirtyControlData(isDirty)} />
                  <Label htmlFor={id} className="cursor-pointer font-normal">
                    {getReasoningEffortLabel(value, t)}
                  </Label>
                </div>
              );
            })}
          </RadioGroup>
        }
      />
    </SettingsGroup>
  );
};

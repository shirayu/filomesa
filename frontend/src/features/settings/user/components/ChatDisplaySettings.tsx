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
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import type { VisualCategory } from "@/constants/visual-categories";
import {
  SESSION_OPEN_SCROLL_POSITION,
  SESSION_OPEN_SCROLL_POSITION_VALUES,
  type SessionOpenScrollPosition,
  USER_SETTING_DEFAULTS,
} from "@/types/api/contracts.gen";

const DEFAULTS = USER_SETTING_DEFAULTS.settings.chat.session_display;

const getSessionOpenScrollPositionLabel = (value: SessionOpenScrollPosition, t: (key: string) => string): string => {
  switch (value) {
    case SESSION_OPEN_SCROLL_POSITION.TOP:
      return t("userSettings.fields.sessionOpenScrollPositionOptions.top");
    case SESSION_OPEN_SCROLL_POSITION.BOTTOM:
      return t("userSettings.fields.sessionOpenScrollPositionOptions.bottom");
  }
};

export type ChatDisplaySettingsValues = {
  sessionOpenScrollPosition: SessionOpenScrollPosition;
  showGenerationTime: boolean;
  keepGenerationTimeAfterCompletion: boolean;
};

type ChatDisplaySettingsProps = {
  settings: ChatDisplaySettingsValues;
  onSettingChange: <K extends keyof ChatDisplaySettingsValues>(key: K, value: ChatDisplaySettingsValues[K]) => void;
  category: VisualCategory;
  dirtyFields?: Record<string, boolean>;
  t: (key: string) => string;
};

export const ChatDisplaySettings = ({
  settings,
  onSettingChange,
  dirtyFields = {},
  category,
  t,
}: ChatDisplaySettingsProps) => {
  return (
    <SettingsGroup title={t("userSettings.groups.chatDisplay")} category={category}>
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULTS.session_open_scroll_position}
            currentValue={settings.sessionOpenScrollPosition}
            onReset={() => onSettingChange("sessionOpenScrollPosition", DEFAULTS.session_open_scroll_position)}
            defaultLabel={getSessionOpenScrollPositionLabel(DEFAULTS.session_open_scroll_position, t)}
          />,
        )}
        dirty={Boolean(dirtyFields["session_display.session_open_scroll_position"])}
        label={
          <Label
            className={settingsDirtyLabelClassName(
              Boolean(dirtyFields["session_display.session_open_scroll_position"]),
            )}
          >
            {t("userSettings.fields.sessionOpenScrollPosition")}
          </Label>
        }
        control={
          <RadioGroup
            value={settings.sessionOpenScrollPosition}
            aria-label={t("userSettings.fields.sessionOpenScrollPosition")}
            className="gap-3 sm:flex"
            onValueChange={(value) => {
              const position = SESSION_OPEN_SCROLL_POSITION_VALUES.find((candidate) => candidate === value);
              if (position) onSettingChange("sessionOpenScrollPosition", position);
            }}
          >
            {SESSION_OPEN_SCROLL_POSITION_VALUES.map((value) => {
              const id = `session-open-scroll-position-${value}`;
              // lint: closed-contract-boundary-exempt - RadioGroupItem value prop is a plain HTML input string-typed API
              const optionValue: string = value;
              return (
                <div key={value} className="flex items-center gap-2">
                  <RadioGroupItem
                    value={optionValue}
                    id={id}
                    {...settingsDirtyControlData(Boolean(dirtyFields["session_display.session_open_scroll_position"]))}
                  />
                  <Label htmlFor={id} className="cursor-pointer font-normal">
                    {getSessionOpenScrollPositionLabel(value, t)}
                  </Label>
                </div>
              );
            })}
          </RadioGroup>
        }
      />

      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULTS.show_generation_time}
            currentValue={settings.showGenerationTime}
            onReset={() => onSettingChange("showGenerationTime", DEFAULTS.show_generation_time)}
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields["session_display.show_generation_time"])}
        label={
          <Label
            htmlFor="show-generation-time"
            className={settingsDirtyLabelClassName(Boolean(dirtyFields["session_display.show_generation_time"]))}
          >
            {t("userSettings.fields.showGenerationTime")}
          </Label>
        }
        control={
          <Checkbox
            id="show-generation-time"
            checked={settings.showGenerationTime}
            onCheckedChange={(checked) => onSettingChange("showGenerationTime", checked === true)}
            className={settingsDirtyFieldClassName(Boolean(dirtyFields["session_display.show_generation_time"]))}
            {...settingsDirtyControlData(Boolean(dirtyFields["session_display.show_generation_time"]))}
          />
        }
      />

      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={DEFAULTS.keep_generation_time_after_completion}
            currentValue={settings.keepGenerationTimeAfterCompletion}
            onReset={() =>
              onSettingChange("keepGenerationTimeAfterCompletion", DEFAULTS.keep_generation_time_after_completion)
            }
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields["session_display.keep_generation_time_after_completion"])}
        label={
          <Label
            htmlFor="keep-generation-time-after-completion"
            className={settingsDirtyLabelClassName(
              Boolean(dirtyFields["session_display.keep_generation_time_after_completion"]),
            )}
          >
            {t("userSettings.fields.keepGenerationTimeAfterCompletion")}
          </Label>
        }
        control={
          <Checkbox
            id="keep-generation-time-after-completion"
            checked={settings.keepGenerationTimeAfterCompletion}
            onCheckedChange={(checked) => onSettingChange("keepGenerationTimeAfterCompletion", checked === true)}
            disabled={!settings.showGenerationTime}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["session_display.keep_generation_time_after_completion"]),
            )}
            {...settingsDirtyControlData(Boolean(dirtyFields["session_display.keep_generation_time_after_completion"]))}
          />
        }
      />
    </SettingsGroup>
  );
};

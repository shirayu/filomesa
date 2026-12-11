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
import { Textarea } from "@/components/ui/textarea";
import type { VisualCategory } from "@/constants/visual-categories";
import { USER_SETTING_DEFAULTS, USER_SETTING_INPUT_CONSTRAINTS } from "@/types/api/contracts.gen";

const TITLE_GENERATION_DEFAULTS = USER_SETTING_DEFAULTS.settings.chat.title_generation;

export type TitleGenerationSettingsValues = {
  autoTitleEnabled: boolean;
  titleGenerationMediaEnabled: boolean;
  autoTitlePrompt: string;
  autoMultipleTitlePrompt: string;
  autoMultipleTitleMaxTokens: number;
  contextMaxChars: number;
};

type TitleGenerationSettingsProps = {
  settings: TitleGenerationSettingsValues;
  onSettingChange: <K extends keyof TitleGenerationSettingsValues>(
    key: K,
    value: TitleGenerationSettingsValues[K],
  ) => void;
  onRequestSettingChange: {
    mediaEnabled: (enabled: boolean) => void;
    contextMaxChars: (value: number) => void;
  };
  validationErrors: Record<string, string>;
  dirtyFields?: Record<string, boolean>;
  category: VisualCategory;
  t: (key: string) => string;
};

export const TitleGenerationSettings = ({
  settings,
  onSettingChange,
  onRequestSettingChange,
  validationErrors,
  dirtyFields = {},
  category,
  t,
}: TitleGenerationSettingsProps) => {
  return (
    <SettingsGroup title={t("userSettings.groups.titleGeneration")} category={category}>
      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={TITLE_GENERATION_DEFAULTS.auto_title_generation_enabled}
            currentValue={settings.autoTitleEnabled}
            onReset={() => onSettingChange("autoTitleEnabled", TITLE_GENERATION_DEFAULTS.auto_title_generation_enabled)}
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields["title_generation.auto_title_generation_enabled"])}
        label={<Label htmlFor="auto-title">{t("userSettings.fields.autoTitleGenerationEnabled")}</Label>}
        control={
          <Checkbox
            id="auto-title"
            checked={settings.autoTitleEnabled}
            onCheckedChange={(checked) => onSettingChange("autoTitleEnabled", checked === true)}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["title_generation.auto_title_generation_enabled"]),
            )}
            {...settingsDirtyControlData(Boolean(dirtyFields["title_generation.auto_title_generation_enabled"]))}
          />
        }
      />

      <SettingsFormRow
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={TITLE_GENERATION_DEFAULTS.title_generation_media_enabled}
            currentValue={settings.titleGenerationMediaEnabled}
            onReset={() =>
              onRequestSettingChange.mediaEnabled(TITLE_GENERATION_DEFAULTS.title_generation_media_enabled)
            }
          />,
        )}
        layout={{ variant: "inline" }}
        dirty={Boolean(dirtyFields["title_generation.title_generation_media_enabled"])}
        label={<Label htmlFor="title-generation-media">{t("userSettings.fields.titleGenerationMediaEnabled")}</Label>}
        control={
          <Checkbox
            id="title-generation-media"
            checked={settings.titleGenerationMediaEnabled}
            onCheckedChange={(checked) => onRequestSettingChange.mediaEnabled(checked === true)}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["title_generation.title_generation_media_enabled"]),
            )}
            {...settingsDirtyControlData(Boolean(dirtyFields["title_generation.title_generation_media_enabled"]))}
          />
        }
      />

      <SettingsFormRow
        dirty={Boolean(dirtyFields["title_generation.auto_title_generation_prompt"])}
        label={
          <Label
            htmlFor="auto-title-prompt"
            className={settingsDirtyLabelClassName(
              Boolean(dirtyFields["title_generation.auto_title_generation_prompt"]),
            )}
          >
            {t("userSettings.fields.autoTitleGenerationPrompt")}
          </Label>
        }
        control={
          <Textarea
            id="auto-title-prompt"
            value={settings.autoTitlePrompt}
            onChange={(e) => onSettingChange("autoTitlePrompt", e.target.value)}
            placeholder={t("userSettings.fields.autoTitleGenerationPromptPlaceholder")}
            rows={3}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["title_generation.auto_title_generation_prompt"]),
              "resize-none",
            )}
            {...settingsDirtyControlData(Boolean(dirtyFields["title_generation.auto_title_generation_prompt"]))}
          />
        }
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={TITLE_GENERATION_DEFAULTS.auto_title_generation_prompt}
            currentValue={settings.autoTitlePrompt}
            onReset={() => onSettingChange("autoTitlePrompt", TITLE_GENERATION_DEFAULTS.auto_title_generation_prompt)}
          />,
        )}
      />

      <SettingsFormRow
        dirty={Boolean(dirtyFields["title_generation.auto_multiple_title_generation_prompt"])}
        label={
          <Label
            htmlFor="auto-multiple-title-prompt"
            className={settingsDirtyLabelClassName(
              Boolean(dirtyFields["title_generation.auto_multiple_title_generation_prompt"]),
            )}
          >
            {t("userSettings.fields.autoMultipleTitleGenerationPrompt")}
          </Label>
        }
        control={
          <Textarea
            id="auto-multiple-title-prompt"
            value={settings.autoMultipleTitlePrompt}
            onChange={(e) => onSettingChange("autoMultipleTitlePrompt", e.target.value)}
            placeholder={t("userSettings.fields.autoMultipleTitleGenerationPromptPlaceholder")}
            rows={3}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["title_generation.auto_multiple_title_generation_prompt"]),
              "resize-none",
            )}
            {...settingsDirtyControlData(
              Boolean(dirtyFields["title_generation.auto_multiple_title_generation_prompt"]),
            )}
          />
        }
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={TITLE_GENERATION_DEFAULTS.auto_multiple_title_generation_prompt}
            currentValue={settings.autoMultipleTitlePrompt}
            onReset={() =>
              onSettingChange(
                "autoMultipleTitlePrompt",
                TITLE_GENERATION_DEFAULTS.auto_multiple_title_generation_prompt,
              )
            }
          />,
        )}
      />

      <SettingsFormRow
        dirty={Boolean(dirtyFields["title_generation.title_generation_context_max_chars"])}
        label={
          <Label
            htmlFor="title-generation-context-max-chars"
            className={settingsDirtyLabelClassName(
              Boolean(dirtyFields["title_generation.title_generation_context_max_chars"]),
            )}
          >
            {t("userSettings.fields.titleGenerationContextMaxChars")}
          </Label>
        }
        control={
          <Input
            id="title-generation-context-max-chars"
            type="number"
            min={USER_SETTING_INPUT_CONSTRAINTS.title_generation_context_max_chars.min}
            max={USER_SETTING_INPUT_CONSTRAINTS.title_generation_context_max_chars.max}
            step={USER_SETTING_INPUT_CONSTRAINTS.title_generation_context_max_chars.step}
            value={settings.contextMaxChars}
            onChange={(e) => onRequestSettingChange.contextMaxChars(Number.parseInt(e.target.value, 10))}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["title_generation.title_generation_context_max_chars"]),
              `${SURFACE_LAYOUT.settingsField.numericControl} ${
                validationErrors["title_generation.title_generation_context_max_chars"] ? "border-destructive" : ""
              }`,
            )}
            {...settingsDirtyControlData(Boolean(dirtyFields["title_generation.title_generation_context_max_chars"]))}
          />
        }
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={TITLE_GENERATION_DEFAULTS.title_generation_context_max_chars}
            currentValue={settings.contextMaxChars}
            onReset={() =>
              onRequestSettingChange.contextMaxChars(TITLE_GENERATION_DEFAULTS.title_generation_context_max_chars)
            }
          />,
        )}
        feedback={{
          error: validationErrors["title_generation.title_generation_context_max_chars"],
          help: t("userSettings.fields.titleGenerationContextMaxCharsHelp"),
        }}
      />

      <SettingsFormRow
        dirty={Boolean(dirtyFields["title_generation.auto_multiple_title_generation_max_tokens"])}
        label={
          <Label
            htmlFor="auto-multiple-title-max-tokens"
            className={settingsDirtyLabelClassName(
              Boolean(dirtyFields["title_generation.auto_multiple_title_generation_max_tokens"]),
            )}
          >
            {t("userSettings.fields.autoMultipleTitleGenerationMaxTokens")}
          </Label>
        }
        control={
          <Input
            id="auto-multiple-title-max-tokens"
            type="number"
            min={1}
            max={4000}
            step={1}
            value={settings.autoMultipleTitleMaxTokens}
            onChange={(e) => onSettingChange("autoMultipleTitleMaxTokens", Number.parseInt(e.target.value, 10))}
            className={settingsDirtyFieldClassName(
              Boolean(dirtyFields["title_generation.auto_multiple_title_generation_max_tokens"]),
              `${SURFACE_LAYOUT.settingsField.numericControl} ${
                validationErrors["title_generation.auto_multiple_title_generation_max_tokens"]
                  ? "border-destructive"
                  : ""
              }`,
            )}
            {...settingsDirtyControlData(
              Boolean(dirtyFields["title_generation.auto_multiple_title_generation_max_tokens"]),
            )}
          />
        }
        defaultHint={settingsDefaultShown(
          <DefaultValueHint
            defaultValue={TITLE_GENERATION_DEFAULTS.auto_multiple_title_generation_max_tokens}
            currentValue={settings.autoMultipleTitleMaxTokens}
            onReset={() =>
              onSettingChange(
                "autoMultipleTitleMaxTokens",
                TITLE_GENERATION_DEFAULTS.auto_multiple_title_generation_max_tokens,
              )
            }
          />,
        )}
        feedback={{ error: validationErrors["title_generation.auto_multiple_title_generation_max_tokens"] }}
      />
    </SettingsGroup>
  );
};

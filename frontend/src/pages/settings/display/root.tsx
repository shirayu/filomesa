import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import {
  DefaultValueHint,
  SettingsFormRow,
  SettingsGroup,
  settingsDefaultShown,
  settingsDirtyControlData,
  settingsDirtyFieldClassName,
  settingsDirtyLabelClassName,
} from "@/components/layout/body";
import { getSettingsBackLink, PageTemplateSection, SettingsFormPageTemplate } from "@/components/layout/page-templates";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { useSettingRegionForm } from "@/features/settings/user/hooks/useSettingRegionForm";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { type UserSetting, useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { Timezone, UpdateDisplaySettingRequest } from "@/types/api/types.gen";
import { zUpdateDisplaySettingRequest } from "@/types/api/zod.gen";

const DEFAULT_TIMEZONE = USER_SETTING_DEFAULTS.settings.display.timezone;

const toTimezone = (value: string): Timezone => (value === "UTC" ? "UTC" : "localtime");

export function SettingsDisplayPage() {
  const { t } = useTranslation();
  usePageTitle(t("userSettings.dashboard.cards./settings/display.title"));
  const route = ROUTES.SETTINGS_DISPLAY_ROOT;
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  const { setting, isLoading } = useUserSetting();
  const { updateDisplaySetting } = useSettingMutations();
  const buildDraft = useCallback(
    (source: UserSetting): UpdateDisplaySettingRequest => ({ timezone: toTimezone(source.settings.display.timezone) }),
    [],
  );
  const form = useSettingRegionForm({
    setting,
    buildDraft,
    schema: zUpdateDisplaySettingRequest,
    save: updateDisplaySetting,
    savedDraftFromResult: (result, submitted) => (result ? buildDraft(result) : submitted),
  });

  const header = {
    title: t("userSettings.dashboard.cards./settings/display.title"),
    icon: Icon,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  if (isLoading) {
    return (
      <SettingsFormPageTemplate backLink={getSettingsBackLink(t("userSettings.dashboard.back"))} header={header}>
        <PageTemplateSection>
          <div>{t("common.states.loading")}</div>
        </PageTemplateSection>
      </SettingsFormPageTemplate>
    );
  }

  return (
    <SettingsFormPageTemplate
      backLink={getSettingsBackLink(t("userSettings.dashboard.back"))}
      header={header}
      formState={{
        isDirty: form.isDirty,
        isSaving: form.isSaving,
        hasErrors: form.hasErrors,
        onSave: () => void form.handleSave(),
        onDiscard: form.resetDraft,
      }}
    >
      <PageTemplateSection>
        <SettingsGroup title={t("userSettings.sections.display")} category={category}>
          <SettingsFormRow
            defaultHint={settingsDefaultShown(
              <DefaultValueHint
                defaultValue={DEFAULT_TIMEZONE}
                currentValue={form.draft.timezone ?? "localtime"}
                onReset={() => form.updateDraft("timezone", toTimezone(DEFAULT_TIMEZONE))}
                defaultLabel={t(`userSettings.fields.timezoneOptions.${DEFAULT_TIMEZONE}`)}
              />,
            )}
            dirty={form.isFieldDirty("timezone")}
            label={
              <Label htmlFor="timezone" className={settingsDirtyLabelClassName(form.isFieldDirty("timezone"))}>
                {t("userSettings.fields.timezone")}
              </Label>
            }
            control={
              <Select
                value={form.draft.timezone ?? "localtime"}
                onValueChange={(value) => form.updateDraft("timezone", toTimezone(value))}
              >
                <SelectTrigger
                  id="timezone"
                  data-testid="settings-display-timezone"
                  className={settingsDirtyFieldClassName(form.isFieldDirty("timezone"))}
                  {...settingsDirtyControlData(form.isFieldDirty("timezone"))}
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="localtime">{t("userSettings.fields.timezoneOptions.localtime")}</SelectItem>
                  <SelectItem value="UTC">{t("userSettings.fields.timezoneOptions.UTC")}</SelectItem>
                </SelectContent>
              </Select>
            }
          />
        </SettingsGroup>
      </PageTemplateSection>
    </SettingsFormPageTemplate>
  );
}

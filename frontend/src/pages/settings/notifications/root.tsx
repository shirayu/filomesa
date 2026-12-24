import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { getSettingsBackLink, PageTemplateSection, SettingsFormPageTemplate } from "@/components/layout/page-templates";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import {
  NotificationSettingsFields,
  type NotificationSettingsValues,
} from "@/features/settings/user/components/NotificationSettingsFields";
import { useSettingRegionForm } from "@/features/settings/user/hooks/useSettingRegionForm";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { type UserSetting, useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UpdateNotificationsSettingRequest } from "@/types/api/types.gen";
import { zUpdateNotificationsSettingRequest } from "@/types/api/zod.gen";

export function SettingsNotificationsPage() {
  const { t } = useTranslation();
  usePageTitle(t("userSettings.dashboard.cards./settings/notifications.title"));
  const route = ROUTES.SETTINGS_NOTIFICATIONS_ROOT;
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  const { setting, isLoading } = useUserSetting();
  const { updateNotificationsSetting } = useSettingMutations();
  const defaults = USER_SETTING_DEFAULTS.settings.notifications.notification_settings;
  const buildDraft = useCallback(
    (source: UserSetting): UpdateNotificationsSettingRequest => ({
      notification_settings: {
        show_success_toasts:
          source.settings.notifications.notification_settings.show_success_toasts ?? defaults.show_success_toasts,
        show_info_toasts:
          source.settings.notifications.notification_settings.show_info_toasts ?? defaults.show_info_toasts,
        record_success_history:
          source.settings.notifications.notification_settings.record_success_history ?? defaults.record_success_history,
        record_info_history:
          source.settings.notifications.notification_settings.record_info_history ?? defaults.record_info_history,
        workflow_notifications_enabled:
          source.settings.notifications.notification_settings.workflow_notifications_enabled ??
          defaults.workflow_notifications_enabled,
        save_error_context:
          source.settings.notifications.notification_settings.save_error_context ?? defaults.save_error_context,
        history_max_items:
          source.settings.notifications.notification_settings.history_max_items ?? defaults.history_max_items,
      },
    }),
    [defaults],
  );
  const form = useSettingRegionForm({
    setting,
    buildDraft,
    schema: zUpdateNotificationsSettingRequest,
    save: updateNotificationsSetting,
    savedDraftFromResult: (result, submitted) => (result ? buildDraft(result) : submitted),
  });
  const settings = form.draft.notification_settings ?? defaults;
  const header = {
    title: t("userSettings.dashboard.cards./settings/notifications.title"),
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

  const updateSetting = <K extends keyof typeof settings>(key: K, value: (typeof settings)[K]) => {
    form.updateDraft("notification_settings", { ...settings, [key]: value });
  };

  const normalizedSettings: NotificationSettingsValues = {
    show_success_toasts: Boolean(settings.show_success_toasts),
    show_info_toasts: Boolean(settings.show_info_toasts),
    record_success_history: Boolean(settings.record_success_history),
    record_info_history: Boolean(settings.record_info_history),
    workflow_notifications_enabled: Boolean(settings.workflow_notifications_enabled),
    save_error_context: Boolean(settings.save_error_context),
    history_max_items: settings.history_max_items ?? defaults.history_max_items,
  };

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
        <NotificationSettingsFields
          settings={normalizedSettings}
          onSettingChange={updateSetting}
          validationError={form.validationErrors["notification_settings.history_max_items"]}
          dirtyFields={form.dirtyFields}
          category={category}
          t={t}
        />
      </PageTemplateSection>
    </SettingsFormPageTemplate>
  );
}

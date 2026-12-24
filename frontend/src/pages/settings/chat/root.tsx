import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { getSettingsBackLink, PageTemplateSection, SettingsFormPageTemplate } from "@/components/layout/page-templates";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { AutoSaveWorkflowExecutionHistorySettings } from "@/features/settings/user/components/AutoSaveWorkflowExecutionHistorySettings";
import { ChatDisplaySettings } from "@/features/settings/user/components/ChatDisplaySettings";
import { ChatHistorySettings } from "@/features/settings/user/components/ChatHistorySettings";
import { ComposerTextDraftSettings } from "@/features/settings/user/components/ComposerTextDraftSettings";
import { ReasoningEffortSettings } from "@/features/settings/user/components/ReasoningEffortSettings";
import { useSettingRegionForm } from "@/features/settings/user/hooks/useSettingRegionForm";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { type UserSetting, useUserSetting } from "@/hooks/useUserSetting";
import {
  SESSION_OPEN_SCROLL_POSITION_VALUES,
  type SessionOpenScrollPosition,
  USER_SETTING_DEFAULTS,
} from "@/types/api/contracts.gen";
import type { UpdateChatSettingRequest } from "@/types/api/types.gen";
import { zUpdateChatSettingRequest } from "@/types/api/zod.gen";

const isSessionOpenScrollPosition = (value: unknown): value is SessionOpenScrollPosition =>
  SESSION_OPEN_SCROLL_POSITION_VALUES.some((candidate) => candidate === value);

export function SettingsChatPage() {
  const { t } = useTranslation();
  usePageTitle(t("userSettings.dashboard.cards./settings/chat.title"));
  const route = ROUTES.SETTINGS_CHAT_ROOT;
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  const { setting, isLoading } = useUserSetting();
  const { updateChatSetting } = useSettingMutations();
  const buildDraft = useCallback(
    (source: UserSetting): UpdateChatSettingRequest => ({
      session_display: source.settings.chat.session_display,
      export: source.settings.chat.export,
      composer_text_draft_persistence_enabled: source.settings.chat.composer_text_draft_persistence_enabled,
      reasoning_effort_default: source.settings.chat.reasoning_effort_default,
      auto_save_workflow_execution_history_enabled: source.settings.chat.auto_save_workflow_execution_history_enabled,
    }),
    [],
  );
  const form = useSettingRegionForm({
    setting,
    buildDraft,
    schema: zUpdateChatSettingRequest,
    save: updateChatSetting,
    savedDraftFromResult: (result, submitted) => (result ? buildDraft(result) : submitted),
  });
  const sessionDisplay = form.draft.session_display ?? USER_SETTING_DEFAULTS.settings.chat.session_display;
  const updateSessionDisplay = (update: Partial<typeof sessionDisplay>) => {
    form.updateDraft("session_display", { ...sessionDisplay, ...update });
  };
  const updateChatDisplayBoolean = (
    key: "showGenerationTime" | "keepGenerationTimeAfterCompletion",
    value: boolean,
  ) => {
    switch (key) {
      case "showGenerationTime":
        updateSessionDisplay({ show_generation_time: value });
        return;
      case "keepGenerationTimeAfterCompletion":
        updateSessionDisplay({ keep_generation_time_after_completion: value });
        return;
    }
  };

  const header = {
    title: t("userSettings.dashboard.cards./settings/chat.title"),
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
        <ChatDisplaySettings
          settings={{
            sessionOpenScrollPosition:
              sessionDisplay.session_open_scroll_position ??
              USER_SETTING_DEFAULTS.settings.chat.session_display.session_open_scroll_position,
            showGenerationTime: Boolean(sessionDisplay.show_generation_time),
            keepGenerationTimeAfterCompletion: Boolean(sessionDisplay.keep_generation_time_after_completion),
          }}
          onSettingChange={(key, value) => {
            switch (key) {
              case "sessionOpenScrollPosition":
                if (isSessionOpenScrollPosition(value)) {
                  updateSessionDisplay({ session_open_scroll_position: value });
                }
                return;
              default:
                if (typeof value === "boolean") updateChatDisplayBoolean(key, value);
                return;
            }
          }}
          dirtyFields={form.dirtyFields}
          category={category}
          t={t}
        />
        <ComposerTextDraftSettings
          enabled={Boolean(
            form.draft.composer_text_draft_persistence_enabled ??
              USER_SETTING_DEFAULTS.settings.chat.composer_text_draft_persistence_enabled,
          )}
          onEnabledChange={(enabled) => form.updateDraft("composer_text_draft_persistence_enabled", enabled)}
          dirty={Boolean(form.dirtyFields.composer_text_draft_persistence_enabled)}
          category={category}
          t={t}
        />
        <AutoSaveWorkflowExecutionHistorySettings
          enabled={Boolean(
            form.draft.auto_save_workflow_execution_history_enabled ??
              USER_SETTING_DEFAULTS.settings.chat.auto_save_workflow_execution_history_enabled,
          )}
          onEnabledChange={(enabled) => form.updateDraft("auto_save_workflow_execution_history_enabled", enabled)}
          dirty={Boolean(form.dirtyFields.auto_save_workflow_execution_history_enabled)}
          category={category}
          t={t}
        />
        <ChatHistorySettings
          settings={{
            showSessionMessageCount: Boolean(sessionDisplay.show_session_message_count),
            showSessionPreview: Boolean(sessionDisplay.show_session_preview),
          }}
          onSettingChange={(key, value) => {
            if (typeof value !== "boolean") return;
            switch (key) {
              case "showSessionMessageCount":
                updateSessionDisplay({ show_session_message_count: value });
                return;
              case "showSessionPreview":
                updateSessionDisplay({ show_session_preview: value });
                return;
            }
          }}
          dirtyFields={form.dirtyFields}
          category={category}
          t={t}
        />
        <ReasoningEffortSettings
          settings={{ reasoningEffortDefault: form.draft.reasoning_effort_default ?? null }}
          onSettingChange={(key, value) => {
            if (key === "reasoningEffortDefault") form.updateDraft("reasoning_effort_default", value);
          }}
          dirtyFields={form.dirtyFields}
          category={category}
          t={t}
        />
      </PageTemplateSection>
    </SettingsFormPageTemplate>
  );
}

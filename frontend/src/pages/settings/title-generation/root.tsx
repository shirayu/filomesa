import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { getSettingsBackLink, PageTemplateSection, SettingsFormPageTemplate } from "@/components/layout/page-templates";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { TitleGenerationModelSettings } from "@/features/settings/user/components/TitleGenerationModelSettings";
import { TitleGenerationSettings } from "@/features/settings/user/components/TitleGenerationSettings";
import { useSettingRegionForm } from "@/features/settings/user/hooks/useSettingRegionForm";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { type UserSetting, useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { UpdateChatSettingRequest } from "@/types/api/types.gen";
import { zUpdateChatSettingRequest } from "@/types/api/zod.gen";

const titleGenerationSchema = zUpdateChatSettingRequest.superRefine((settings, context) => {
  if (
    settings.title_generation?.title_generation_model_enabled &&
    !settings.title_generation.title_generation_model_id
  ) {
    context.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["title_generation", "title_generation_model_id"],
      message: "A model is required when the dedicated title model is enabled",
    });
  }
});

export function SettingsTitleGenerationPage() {
  const { t } = useTranslation();
  const route = ROUTES.SETTINGS_TITLE_GENERATION_ROOT;
  const routeTitle = t("userSettings.dashboard.cards./settings/title-generation.title");
  usePageTitle(routeTitle);
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  const { setting, isLoading } = useUserSetting();
  const { updateChatSetting } = useSettingMutations();
  const buildDraft = useCallback(
    (source: UserSetting): UpdateChatSettingRequest => ({
      title_generation: source.settings.chat.title_generation,
    }),
    [],
  );
  const form = useSettingRegionForm({
    setting,
    buildDraft,
    schema: titleGenerationSchema,
    save: updateChatSetting,
    savedDraftFromResult: (result, submitted) => (result ? buildDraft(result) : submitted),
  });
  const titleGeneration = form.draft.title_generation ?? USER_SETTING_DEFAULTS.settings.chat.title_generation;
  const updateTitleGeneration = (update: Partial<typeof titleGeneration>) => {
    form.updateDraft("title_generation", { ...titleGeneration, ...update });
  };

  const header = {
    title: routeTitle,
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
        <TitleGenerationModelSettings
          enabled={Boolean(titleGeneration.title_generation_model_enabled)}
          modelId={titleGeneration.title_generation_model_id ?? null}
          onEnabledChange={(enabled) => updateTitleGeneration({ title_generation_model_enabled: enabled })}
          onModelChange={(modelId) => updateTitleGeneration({ title_generation_model_id: modelId })}
          dirtyFields={form.dirtyFields}
          category={category}
        />
        <TitleGenerationSettings
          settings={{
            autoTitleEnabled: Boolean(titleGeneration.auto_title_generation_enabled),
            titleGenerationMediaEnabled: Boolean(titleGeneration.title_generation_media_enabled),
            autoTitlePrompt: titleGeneration.auto_title_generation_prompt ?? "",
            autoMultipleTitlePrompt: titleGeneration.auto_multiple_title_generation_prompt ?? "",
            autoMultipleTitleMaxTokens: titleGeneration.auto_multiple_title_generation_max_tokens ?? 1,
            contextMaxChars:
              titleGeneration.title_generation_context_max_chars ??
              USER_SETTING_DEFAULTS.settings.chat.title_generation.title_generation_context_max_chars,
          }}
          onRequestSettingChange={{
            mediaEnabled: (enabled) => updateTitleGeneration({ title_generation_media_enabled: enabled }),
            contextMaxChars: (value) => updateTitleGeneration({ title_generation_context_max_chars: value }),
          }}
          onSettingChange={(key, value) => {
            switch (key) {
              case "autoTitleEnabled":
                if (typeof value === "boolean") updateTitleGeneration({ auto_title_generation_enabled: value });
                return;
              case "autoTitlePrompt":
                if (typeof value === "string") updateTitleGeneration({ auto_title_generation_prompt: value });
                return;
              case "autoMultipleTitlePrompt":
                if (typeof value === "string") updateTitleGeneration({ auto_multiple_title_generation_prompt: value });
                return;
              case "autoMultipleTitleMaxTokens":
                if (typeof value === "number")
                  updateTitleGeneration({ auto_multiple_title_generation_max_tokens: value });
                return;
            }
          }}
          validationErrors={form.validationErrors}
          dirtyFields={form.dirtyFields}
          category={category}
          t={t}
        />
      </PageTemplateSection>
    </SettingsFormPageTemplate>
  );
}

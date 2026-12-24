import { useCallback, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import { DefaultValueHint, SettingsSection, settingsDefaultShown } from "@/components/layout/body";
import { getSettingsBackLink, PageTemplateSection, SettingsFormPageTemplate } from "@/components/layout/page-templates";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { ClientImageResizeSettings } from "@/features/settings/user/components/ClientImageResizeSettings";
import { LongTextPasteSettings } from "@/features/settings/user/components/LongTextPasteSettings";
import { MediaCleanupPolicySettings } from "@/features/settings/user/components/MediaCleanupPolicySettings";
import { useSettingRegionForm } from "@/features/settings/user/hooks/useSettingRegionForm";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import { type UserSetting, useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { MediaCleanupMode } from "@/types/api/types.gen";
import { zMediaCleanupMode, zUpdateMediaCleanupSettingRequest } from "@/types/api/zod.gen";
import { parseByteSize, parseDurationSeconds } from "@/types/semantic-types.gen";

const MEDIA_CLEANUP_POLICY_SHIPPED_DEFAULT = USER_SETTING_DEFAULTS.settings.media_cleanup.media_cleanup_policy;
const AUTO_ATTACH_DRAFT_GROUP = [
  ["long_text_paste_auto_attach_enabled", "long_text_paste_auto_attach_threshold_input"],
];
const MEDIA_CLEANUP_DRAFT_FIELDS = [["media_cleanup_policy"]];

type AttachmentsDraft = {
  client_image_resize_enabled: boolean;
  long_text_paste_auto_attach_enabled: boolean;
  long_text_paste_auto_attach_threshold_input: number;
};

type MediaCleanupDraft = {
  media_cleanup_policy: {
    mode: MediaCleanupMode;
    delayed_seconds: number | null;
  };
};

const mediaCleanupSettingSchema = zUpdateMediaCleanupSettingRequest.superRefine((value, context) => {
  if (value.media_cleanup_policy.mode === "delayed" && value.media_cleanup_policy.delayed_seconds === null) {
    context.addIssue({
      code: "custom",
      path: ["media_cleanup_policy", "delayed_seconds"],
      message: "A delay is required when delayed cleanup is selected",
    });
  }
});

const buildMediaCleanupDraft = (source: UserSetting): MediaCleanupDraft => ({
  media_cleanup_policy: {
    mode: source.settings.media_cleanup.media_cleanup_policy?.mode ?? "inherit",
    delayed_seconds: source.settings.media_cleanup.media_cleanup_policy?.delayed_seconds ?? null,
  },
});

export function SettingsMediaPage() {
  const { t } = useTranslation();
  const route = ROUTES.SETTINGS_MEDIA_ROOT;
  const title = t("userSettings.dashboard.cards./settings/media.title");
  usePageTitle(title);
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  const { setting, isLoading } = useUserSetting();
  const { updateAttachmentsSetting, updateMediaCleanupSetting } = useSettingMutations();

  const buildAttachmentsDraft = useCallback(
    (source: UserSetting): AttachmentsDraft => ({
      client_image_resize_enabled: source.settings.attachments.client_image_resize_enabled,
      long_text_paste_auto_attach_enabled:
        source.settings.attachments.long_text_paste_auto_attach_threshold_bytes !== null,
      long_text_paste_auto_attach_threshold_input:
        source.settings.attachments.long_text_paste_auto_attach_threshold_bytes ??
        USER_SETTING_DEFAULTS.settings.attachments.long_text_paste_auto_attach_threshold_bytes,
    }),
    [],
  );
  const attachmentsForm = useSettingRegionForm({
    setting,
    buildDraft: buildAttachmentsDraft,
    schema: z.object({
      client_image_resize_enabled: z.boolean(),
      long_text_paste_auto_attach_enabled: z.boolean(),
      long_text_paste_auto_attach_threshold_input: z.number().int().positive(),
    }),
    save: (draft) =>
      updateAttachmentsSetting({
        client_image_resize_enabled: draft.client_image_resize_enabled,
        long_text_paste_auto_attach_threshold_bytes: draft.long_text_paste_auto_attach_enabled
          ? parseByteSize(draft.long_text_paste_auto_attach_threshold_input)
          : null,
      }),
    savedDraftFromResult: (result, submitted) => (result ? buildAttachmentsDraft(result) : submitted),
    groupedFieldGroups: AUTO_ATTACH_DRAFT_GROUP,
  });
  const cleanupForm = useSettingRegionForm({
    setting,
    buildDraft: buildMediaCleanupDraft,
    schema: mediaCleanupSettingSchema,
    save: (draft: MediaCleanupDraft) => {
      const policy = draft.media_cleanup_policy;
      return updateMediaCleanupSetting({
        media_cleanup_policy: {
          mode: policy.mode,
          delayed_seconds: policy.delayed_seconds === null ? null : parseDurationSeconds(policy.delayed_seconds),
        },
      });
    },
    savedDraftFromResult: (result, submitted) => (result ? buildMediaCleanupDraft(result) : submitted),
    groupedFields: MEDIA_CLEANUP_DRAFT_FIELDS,
  });

  const allowedModes = useMemo(
    () => setting.media_cleanup_policy_allowed_modes ?? zMediaCleanupMode.options,
    [setting.media_cleanup_policy_allowed_modes],
  );
  const effectivePolicy = setting.media_cleanup_policy_effective ??
    setting.media_cleanup_policy_admin ?? { mode: "never" as const };
  const updatePolicy = useCallback(
    (update: Partial<MediaCleanupDraft["media_cleanup_policy"]>) => {
      cleanupForm.updateDraft("media_cleanup_policy", { ...cleanupForm.draft.media_cleanup_policy, ...update });
    },
    [cleanupForm],
  );
  const handleSave = useCallback(async () => {
    if (attachmentsForm.isDirty) await attachmentsForm.handleSave();
    if (cleanupForm.isDirty) await cleanupForm.handleSave();
  }, [attachmentsForm, cleanupForm]);
  const handleDiscard = useCallback(() => {
    attachmentsForm.resetDraft();
    cleanupForm.resetDraft();
  }, [attachmentsForm, cleanupForm]);

  const header = { title, icon: Icon, iconClassName: tone.icon, iconSurfaceClassName: tone.surface };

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
        isDirty: attachmentsForm.isDirty || cleanupForm.isDirty,
        isSaving: attachmentsForm.isSaving || cleanupForm.isSaving,
        hasErrors: attachmentsForm.hasErrors || cleanupForm.hasErrors,
        onSave: () => void handleSave(),
        onDiscard: handleDiscard,
      }}
    >
      <PageTemplateSection>
        <SettingsSection title={t("userSettings.sections.imageProcessing")} category={category}>
          <ClientImageResizeSettings
            setting={setting}
            enabled={Boolean(attachmentsForm.draft.client_image_resize_enabled)}
            isDirty={attachmentsForm.isFieldDirty("client_image_resize_enabled")}
            category={category}
            onEnabledChange={(value) => attachmentsForm.updateDraft("client_image_resize_enabled", value)}
            t={t}
          />
        </SettingsSection>
        <SettingsSection title={t("userSettings.sections.textAttachments")} category={category}>
          <LongTextPasteSettings
            settings={{
              enabled: attachmentsForm.draft.long_text_paste_auto_attach_enabled,
              thresholdInput: attachmentsForm.draft.long_text_paste_auto_attach_threshold_input,
            }}
            onSettingChange={(key, value) => {
              switch (key) {
                case "enabled":
                  if (typeof value === "boolean")
                    attachmentsForm.updateDraft("long_text_paste_auto_attach_enabled", value);
                  return;
                case "thresholdInput":
                  if (typeof value === "number") {
                    attachmentsForm.updateDraft("long_text_paste_auto_attach_threshold_input", value);
                  }
                  return;
              }
            }}
            validationError={attachmentsForm.validationErrors.long_text_paste_auto_attach_threshold_input}
            dirtyFields={attachmentsForm.dirtyFields}
            category={category}
            t={t}
          />
        </SettingsSection>
        <SettingsSection title={t("userSettings.sections.mediaRetention")} category={category}>
          <MediaCleanupPolicySettings
            state={{
              values: {
                mode: cleanupForm.draft.media_cleanup_policy.mode,
                delayedSeconds: cleanupForm.draft.media_cleanup_policy.delayed_seconds,
              },
              allowedModes,
              isDirty: cleanupForm.isFieldDirty("media_cleanup_policy"),
              delayedSecondsError: cleanupForm.validationErrors["media_cleanup_policy.delayed_seconds"],
            }}
            actions={{
              onModeChange: (mode) =>
                updatePolicy({
                  mode,
                  delayed_seconds: mode === "delayed" ? cleanupForm.draft.media_cleanup_policy.delayed_seconds : null,
                }),
              onDelayedSecondsChange: (delayedSeconds) => updatePolicy({ delayed_seconds: delayedSeconds }),
            }}
            defaultHint={settingsDefaultShown(
              <DefaultValueHint
                defaultValue={MEDIA_CLEANUP_POLICY_SHIPPED_DEFAULT.mode}
                currentValue={cleanupForm.draft.media_cleanup_policy.mode}
                defaultLabel={t(
                  `userSettings.fields.mediaCleanupPolicyOptions.${MEDIA_CLEANUP_POLICY_SHIPPED_DEFAULT.mode}`,
                )}
                onReset={() =>
                  updatePolicy({
                    mode: MEDIA_CLEANUP_POLICY_SHIPPED_DEFAULT.mode,
                    delayed_seconds: MEDIA_CLEANUP_POLICY_SHIPPED_DEFAULT.delayed_seconds,
                  })
                }
              />,
            )}
            copy={{
              sectionTitle: t("userSettings.groups.mediaCleanupPolicy"),
              description: t("userSettings.fields.mediaCleanupPolicyDescription"),
              policyLabel: t("userSettings.fields.mediaCleanupPolicy"),
              delayedSecondsLabel: t("userSettings.fields.mediaCleanupPolicyDelayedSeconds"),
              inheritCurrentLabel: t("userSettings.fields.mediaCleanupPolicyInheritCurrent"),
              modeLabels: {
                inherit: t("userSettings.fields.mediaCleanupPolicyOptions.inherit"),
                never: t("userSettings.fields.mediaCleanupPolicyOptions.never"),
                delayed: t("userSettings.fields.mediaCleanupPolicyOptions.delayed"),
                immediate: t("userSettings.fields.mediaCleanupPolicyOptions.immediate"),
              },
            }}
            status={{ effectivePolicy }}
            category={category}
            headingLevel="h3"
          />
        </SettingsSection>
      </PageTemplateSection>
    </SettingsFormPageTemplate>
  );
}

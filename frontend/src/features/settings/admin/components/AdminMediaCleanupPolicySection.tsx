import type { TFunction } from "i18next";
import { DefaultValueHint, settingsDefaultShown } from "@/components/layout/body";
import type { VisualCategory } from "@/constants/visual-categories";
import type { useAdminMediaCleanupPolicyForm } from "@/features/settings/admin/hooks/useAdminMediaCleanupPolicyForm";
import { MEDIA_CLEANUP_POLICY_DEFAULT } from "@/features/settings/admin/utils/settingDefaults";
import { MediaCleanupPolicySettings } from "@/features/settings/user/components/MediaCleanupPolicySettings";

type AdminMediaCleanupPolicySectionProps = {
  policy: ReturnType<typeof useAdminMediaCleanupPolicyForm>;
  t: TFunction;
  category?: VisualCategory;
  headingLevel?: "h2" | "h3";
};

export function AdminMediaCleanupPolicySection({
  policy,
  t,
  category,
  headingLevel,
}: AdminMediaCleanupPolicySectionProps) {
  const resetToDefaultMode = () =>
    policy.setValues((current) => ({
      ...current,
      mode: MEDIA_CLEANUP_POLICY_DEFAULT.mode,
      delayedSeconds: MEDIA_CLEANUP_POLICY_DEFAULT.delayed_seconds ?? null,
    }));
  return (
    <MediaCleanupPolicySettings
      state={{
        values: policy.values,
        allowedModes: policy.allowedModes,
        isDirty: policy.isDirty,
        delayedSecondsError: policy.delayedSecondsError,
      }}
      actions={{
        onModeChange: (mode) =>
          policy.setValues((current) => ({
            ...current,
            mode,
            delayedSeconds: mode === "delayed" ? current.delayedSeconds : null,
          })),
        onDelayedSecondsChange: (delayedSeconds) => policy.setValues((current) => ({ ...current, delayedSeconds })),
      }}
      copy={{
        sectionTitle: t("settings.sections.mediaCleanupPolicy"),
        description: t("settings.fields.mediaCleanupPolicyDescription"),
        policyLabel: t("settings.fields.mediaCleanupPolicy"),
        delayedSecondsLabel: t("settings.fields.mediaCleanupPolicyDelayedSeconds"),
        inheritCurrentLabel: t("settings.fields.mediaCleanupPolicyInheritCurrent"),
        modeLabels: {
          inherit: t("settings.fields.mediaCleanupPolicyOptions.inherit"),
          never: t("settings.fields.mediaCleanupPolicyOptions.never"),
          delayed: t("settings.fields.mediaCleanupPolicyOptions.delayed"),
          immediate: t("settings.fields.mediaCleanupPolicyOptions.immediate"),
        },
      }}
      defaultHint={settingsDefaultShown(
        <DefaultValueHint
          defaultValue={MEDIA_CLEANUP_POLICY_DEFAULT.mode}
          currentValue={policy.values.mode}
          defaultLabel={t(`settings.fields.mediaCleanupPolicyOptions.${MEDIA_CLEANUP_POLICY_DEFAULT.mode}`)}
          onReset={resetToDefaultMode}
        />,
      )}
      category={category}
      headingLevel={headingLevel}
    />
  );
}

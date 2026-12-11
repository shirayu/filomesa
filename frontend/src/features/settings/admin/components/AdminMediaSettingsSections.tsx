import type { TFunction } from "i18next";
import type { ReactNode } from "react";
import type { UseFormReturn } from "react-hook-form";
import {
  SettingsApplyStateNotice,
  SettingsFormRow,
  SettingsGroup,
  SettingsSection,
  settingsDefaultShown,
} from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { TypedFormControl } from "@/components/ui/form-field";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { AdminMediaCleanupPolicySection } from "@/features/settings/admin/components/AdminMediaCleanupPolicySection";
import type { useAdminMediaCleanupPolicyForm } from "@/features/settings/admin/hooks/useAdminMediaCleanupPolicyForm";
import {
  type MediaSettingsFormData,
  type MediaSettingsSubmitData,
  mediaSettingsDefaults,
} from "@/features/settings/admin/utils/mediaSettingsForm";
import type { MediaSettingsResponse } from "@/types/api/types.gen";
import { type ByteSize, parseByteSize } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";

type MediaSettingsSectionsProps = {
  media: MediaSettingsResponse;
  form: {
    control: UseFormReturn<MediaSettingsFormData, unknown, MediaSettingsSubmitData>["control"];
    defaultHint: (
      name: keyof MediaSettingsFormData & string,
      formatValue?: (value: number) => string,
      defaultLabel?: string,
    ) => ReactNode;
    dirtyFields: UseFormReturn<MediaSettingsFormData, unknown, MediaSettingsSubmitData>["formState"]["dirtyFields"];
    errors: UseFormReturn<MediaSettingsFormData, unknown, MediaSettingsSubmitData>["formState"]["errors"];
    values: {
      maxBytes?: ByteSize;
      smallImageThreshold?: ByteSize;
      messageTextMaxBytes?: ByteSize;
    };
  };
  cleanupPolicy: ReturnType<typeof useAdminMediaCleanupPolicyForm>;
  policyOptions: { value: string; label: string }[];
  category: VisualCategory;
  t: TFunction;
};

export function AdminMediaSettingsSections({
  media,
  form,
  cleanupPolicy,
  policyOptions,
  category,
  t,
}: MediaSettingsSectionsProps) {
  const { control, defaultHint, dirtyFields, errors, values } = form;
  const defaultPolicyLabel = policyOptions.find(
    (option) => option.value === mediaSettingsDefaults.client_image_resize_policy,
  )?.label;

  return (
    <>
      <SettingsSection title={t("settings.sections.imageProcessing")} category={category}>
        <SettingsGroup title={t("settings.sections.clientImageResize")} headingLevel="h3">
          <SettingsApplyStateNotice
            state={media.client_image_resize_apply_state}
            activeValues={[
              {
                label: t("settings.fields.clientImageResizePolicy"),
                value: media.active_client_image_resize_policy,
              },
            ]}
          />
          <SettingsFormRow
            dirty={Boolean(dirtyFields.client_image_resize_policy)}
            label={<Label htmlFor="client_image_resize_policy">{t("settings.fields.clientImageResizePolicy")}</Label>}
            control={
              <TypedFormControl
                control={control}
                name="client_image_resize_policy"
                type="select"
                options={policyOptions}
                className={SURFACE_LAYOUT.settingsField.selectControl}
              />
            }
            defaultHint={settingsDefaultShown(defaultHint("client_image_resize_policy", undefined, defaultPolicyLabel))}
            feedback={{ error: errors.client_image_resize_policy?.message }}
          />
        </SettingsGroup>

        <SettingsGroup title={t("settings.sections.clientImageResizeStrategy")} headingLevel="h3">
          <SettingsApplyStateNotice
            state={media.client_image_resize_strategy_apply_state}
            activeValues={[
              {
                label: t("settings.fields.clientImageResizeMaxSidePx"),
                value: media.active_client_image_resize_max_side_px,
              },
              {
                label: t("settings.fields.clientImageResizeMaxBytes"),
                value: formatBytes(media.active_client_image_resize_max_bytes),
              },
              {
                label: t("settings.fields.clientImageResizeAvifQualityRatio"),
                value: media.active_client_image_resize_avif_quality_ratio,
              },
            ]}
          />
          <SettingsFormRow
            dirty={Boolean(dirtyFields.client_image_resize_max_side_px)}
            label={
              <Label htmlFor="client_image_resize_max_side_px">{t("settings.fields.clientImageResizeMaxSidePx")}</Label>
            }
            control={
              <TypedFormControl
                control={control}
                name="client_image_resize_max_side_px"
                type="number"
                min={1}
                step={1}
                className={SURFACE_LAYOUT.settingsField.numericControl}
              />
            }
            defaultHint={settingsDefaultShown(defaultHint("client_image_resize_max_side_px"))}
            feedback={{ error: errors.client_image_resize_max_side_px?.message }}
          />
          <SettingsFormRow
            dirty={Boolean(dirtyFields.client_image_resize_max_bytes)}
            label={
              <Label htmlFor="client_image_resize_max_bytes">{t("settings.fields.clientImageResizeMaxBytes")}</Label>
            }
            control={
              <TypedFormControl
                control={control}
                name="client_image_resize_max_bytes"
                type="number"
                min={0}
                step={1}
                className={SURFACE_LAYOUT.settingsField.numericControl}
              />
            }
            defaultHint={settingsDefaultShown(defaultHint("client_image_resize_max_bytes", formatBytes))}
            feedback={{
              error: errors.client_image_resize_max_bytes?.message,
              help: `(${formatBytes(parseByteSize(values.maxBytes ?? 0))})`,
            }}
          />
          <SettingsFormRow
            dirty={Boolean(dirtyFields.client_image_resize_avif_quality_ratio)}
            label={
              <Label htmlFor="client_image_resize_avif_quality_ratio">
                {t("settings.fields.clientImageResizeAvifQualityRatio")}
              </Label>
            }
            control={
              <TypedFormControl
                control={control}
                name="client_image_resize_avif_quality_ratio"
                type="number"
                min={0}
                max={1}
                step="any"
                className={SURFACE_LAYOUT.settingsField.numericControl}
              />
            }
            defaultHint={settingsDefaultShown(defaultHint("client_image_resize_avif_quality_ratio"))}
            feedback={{ error: errors.client_image_resize_avif_quality_ratio?.message }}
          />
        </SettingsGroup>

        <SettingsGroup title={t("settings.sections.smallImageQuality")} headingLevel="h3">
          <SettingsApplyStateNotice
            state={media.small_image_quality_apply_state}
            activeValues={[
              {
                label: t("settings.fields.smallImageQualityThresholdBytes"),
                value: formatBytes(media.active_small_image_quality_threshold_bytes),
              },
              { label: t("settings.fields.smallImageQuality"), value: media.active_small_image_quality },
            ]}
          />
          <SettingsFormRow
            dirty={Boolean(dirtyFields.small_image_quality_threshold_bytes)}
            label={
              <Label htmlFor="small_image_quality_threshold_bytes">
                {t("settings.fields.smallImageQualityThresholdBytes")}
              </Label>
            }
            control={
              <TypedFormControl
                control={control}
                name="small_image_quality_threshold_bytes"
                type="number"
                min={0}
                step={1}
                className={SURFACE_LAYOUT.settingsField.numericControl}
              />
            }
            defaultHint={settingsDefaultShown(defaultHint("small_image_quality_threshold_bytes", formatBytes))}
            feedback={{
              error: errors.small_image_quality_threshold_bytes?.message,
              help: `(${formatBytes(parseByteSize(values.smallImageThreshold ?? 0))})`,
            }}
          />
          <SettingsFormRow
            dirty={Boolean(dirtyFields.small_image_quality)}
            label={<Label htmlFor="small_image_quality">{t("settings.fields.smallImageQuality")}</Label>}
            control={
              <TypedFormControl
                control={control}
                name="small_image_quality"
                type="number"
                min={1}
                max={100}
                step={1}
                className={SURFACE_LAYOUT.settingsField.numericControl}
              />
            }
            defaultHint={settingsDefaultShown(defaultHint("small_image_quality"))}
            feedback={{ error: errors.small_image_quality?.message }}
          />
        </SettingsGroup>
      </SettingsSection>

      <SettingsSection title={t("settings.sections.textAttachments")} category={category}>
        <SettingsGroup title={t("settings.sections.textAttachment")} headingLevel="h3">
          <SettingsApplyStateNotice
            state={media.message_text_apply_state}
            activeValues={[
              {
                label: t("settings.fields.messageTextMaxBytes"),
                value: formatBytes(media.active_message_text_max_bytes),
              },
            ]}
          />
          <SettingsFormRow
            dirty={Boolean(dirtyFields.message_text_max_bytes)}
            label={<Label htmlFor="message_text_max_bytes">{t("settings.fields.messageTextMaxBytes")}</Label>}
            control={
              <TypedFormControl
                control={control}
                name="message_text_max_bytes"
                type="number"
                min={0}
                step={1}
                className={SURFACE_LAYOUT.settingsField.numericControl}
              />
            }
            defaultHint={settingsDefaultShown(defaultHint("message_text_max_bytes", formatBytes))}
            feedback={{
              error: errors.message_text_max_bytes?.message,
              help: `(${formatBytes(parseByteSize(values.messageTextMaxBytes ?? 0))})`,
            }}
          />
        </SettingsGroup>
      </SettingsSection>

      <SettingsSection title={t("settings.sections.mediaRetention")} category={category}>
        <AdminMediaCleanupPolicySection policy={cleanupPolicy} headingLevel="h3" t={t} />
      </SettingsSection>
    </>
  );
}

import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback, useEffect, useMemo } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import type { AdminSettingsPageFormActions } from "@/components/layout/admin-settings-page-template";
import type { VisualCategory } from "@/constants/visual-categories";
import { AdminMediaSettingsSections } from "@/features/settings/admin/components/AdminMediaSettingsSections";
import { useAdminMediaCleanupPolicyForm } from "@/features/settings/admin/hooks/useAdminMediaCleanupPolicyForm";
import { useDefaultHint } from "@/features/settings/admin/hooks/useDefaultHint";
import {
  formValuesFromMedia,
  type MediaSettingsFormData,
  type MediaSettingsSubmitData,
  mediaSettingsDefaults,
  mediaSettingsSchema,
} from "@/features/settings/admin/utils/mediaSettingsForm";
import { buildMediaSettingsRequest } from "@/features/settings/admin/utils/mediaSettingsPayload";
import { useUpdateMediaSettings } from "@/hooks/resources/useSettings";
import { useSynchronizedFormDraft } from "@/hooks/useSynchronizedFormDraft";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { parseByteSize, trustedByteSize } from "@/types/semantic-types.gen";

const parseByteSizeForDisplay = (value: number | undefined) => {
  if (value === undefined || !Number.isInteger(value) || value < 0) {
    return trustedByteSize(0);
  }
  return parseByteSize(value);
};

export function AdminMediaSettingsForm({
  settings,
  onEditSuccess,
  setPageFormActions,
  category,
}: {
  settings: SystemSettingsResponse;
  onEditSuccess: () => void;
  setPageFormActions: (actions: AdminSettingsPageFormActions | null) => void;
  category: VisualCategory;
}) {
  const { t } = useTranslation();
  const media = settings.media;
  const updateSettingsMutation = useUpdateMediaSettings();
  const { isPending, mutateAsync } = updateSettingsMutation;
  const cleanupPolicy = useAdminMediaCleanupPolicyForm(settings, onEditSuccess);
  const policyOptions = useMemo(
    () => [
      { value: "required", label: t("settings.edit.clientImageResize.policies.required") },
      { value: "user_configurable", label: t("settings.edit.clientImageResize.policies.user_configurable") },
      { value: "disabled", label: t("settings.edit.clientImageResize.policies.disabled") },
    ],
    [t],
  );
  const {
    control,
    handleSubmit,
    reset,
    getValues,
    setValue,
    formState: { dirtyFields, errors, isDirty, isSubmitting },
  } = useForm<MediaSettingsFormData, unknown, MediaSettingsSubmitData>({
    resolver: zodResolver(mediaSettingsSchema),
    defaultValues: formValuesFromMedia(media),
  });
  const defaultHint = useDefaultHint({ control, setValue }, mediaSettingsDefaults);
  const isSaving = isSubmitting || isPending || cleanupPolicy.isSaving;
  const hasErrors = Object.keys(errors).length > 0 || cleanupPolicy.hasErrors;
  const savedValues = useMemo(() => formValuesFromMedia(media), [media]);
  const { discard, save } = useSynchronizedFormDraft({ values: savedValues, getValues, reset });

  const onSubmit = useCallback(
    async (data: MediaSettingsSubmitData) => {
      cleanupPolicy.save();
      if (isDirty) {
        const updateData = buildMediaSettingsRequest(settings, {
          client_image_resize_policy: data.client_image_resize_policy,
          client_image_resize_max_side_px: data.client_image_resize_max_side_px,
          client_image_resize_max_bytes: parseByteSize(data.client_image_resize_max_bytes),
          client_image_resize_avif_quality_ratio: data.client_image_resize_avif_quality_ratio,
          small_image_quality_threshold_bytes: parseByteSize(data.small_image_quality_threshold_bytes),
          small_image_quality: data.small_image_quality,
          message_text_max_bytes: parseByteSize(data.message_text_max_bytes),
        });

        await save(
          () => mutateAsync(updateData),
          (savedSettings) => formValuesFromMedia(savedSettings.media),
        );
        onEditSuccess();
      }
    },
    [cleanupPolicy, isDirty, mutateAsync, onEditSuccess, save, settings],
  );

  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: publishes form actions to the page header context, an external store for this component
    setPageFormActions({
      isDirty: isDirty || cleanupPolicy.isDirty,
      isSaving,
      hasErrors,
      onDiscard: () => {
        discard();
        cleanupPolicy.reset();
      },
      onSave: handleSubmit(onSubmit),
    });
  }, [cleanupPolicy, discard, handleSubmit, hasErrors, isDirty, isSaving, onSubmit, setPageFormActions]);

  useEffect(() => () => setPageFormActions(null), [setPageFormActions]);

  const [resizeMaxBytes, smallImageThresholdBytes, messageTextBytes] = useWatch({
    control,
    name: ["client_image_resize_max_bytes", "small_image_quality_threshold_bytes", "message_text_max_bytes"],
  });
  return (
    <AdminMediaSettingsSections
      media={media}
      form={{
        control,
        defaultHint,
        dirtyFields,
        errors,
        values: {
          maxBytes: parseByteSizeForDisplay(resizeMaxBytes),
          smallImageThreshold: parseByteSizeForDisplay(smallImageThresholdBytes),
          messageTextMaxBytes: parseByteSizeForDisplay(messageTextBytes),
        },
      }}
      cleanupPolicy={cleanupPolicy}
      policyOptions={policyOptions}
      category={category}
      t={t}
    />
  );
}

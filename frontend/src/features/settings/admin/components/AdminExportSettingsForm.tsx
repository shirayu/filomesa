import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback, useEffect, useMemo } from "react";
import { useForm, useWatch } from "react-hook-form";
import { useTranslation } from "react-i18next";
import type { AdminSettingsPageFormActions } from "@/components/layout/admin-settings-page-template";
import { SettingsFormRow, SettingsGroup, SettingsSection, settingsDefaultShown } from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { TypedFormControl } from "@/components/ui/form-field";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { useDefaultHint } from "@/features/settings/admin/hooks/useDefaultHint";
import {
  buildExportLimitSettingsRequest,
  type ExportLimitSettingsFormData,
  type ExportLimitSettingsSubmitData,
  exportLimitDefaults,
  exportLimitSettingsSchema,
  formValuesFromExportLimits,
} from "@/features/settings/admin/utils/exportLimitSettingsForm";
import { useUpdateExportLimitSettings } from "@/hooks/resources/useSettings";
import { useSynchronizedFormDraft } from "@/hooks/useSynchronizedFormDraft";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { formatBytes } from "@/utils/formatBytes";

export function AdminExportSettingsForm({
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
  const { isPending, mutateAsync } = useUpdateExportLimitSettings();
  const exportSettings = settings.export;
  const {
    control,
    reset,
    getValues,
    setValue,
    handleSubmit,
    formState: { dirtyFields, errors, isDirty, isSubmitting },
  } = useForm<ExportLimitSettingsFormData, unknown, ExportLimitSettingsSubmitData>({
    resolver: zodResolver(exportLimitSettingsSchema),
    defaultValues: formValuesFromExportLimits(exportSettings),
  });
  const currentValues = useWatch({ control });
  const defaultHint = useDefaultHint({ control, setValue }, exportLimitDefaults);
  const isSaving = isSubmitting || isPending;
  const hasErrors = Object.keys(errors).length > 0;
  const savedValues = useMemo(() => formValuesFromExportLimits(exportSettings), [exportSettings]);
  const { discard, save } = useSynchronizedFormDraft({ values: savedValues, getValues, reset });

  const onSubmit = useCallback(
    async (data: ExportLimitSettingsSubmitData) => {
      if (!isDirty) return;
      await save(
        () => mutateAsync(buildExportLimitSettingsRequest(data)),
        (savedSettings) => formValuesFromExportLimits(savedSettings.export),
      );
      onEditSuccess();
    },
    [isDirty, mutateAsync, onEditSuccess, save],
  );

  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: publishes form actions to the page header context, an external store for this component
    setPageFormActions({
      isDirty,
      isSaving,
      hasErrors,
      onDiscard: discard,
      onSave: handleSubmit(onSubmit),
    });
  }, [discard, handleSubmit, hasErrors, isDirty, isSaving, onSubmit, setPageFormActions]);

  useEffect(() => () => setPageFormActions(null), [setPageFormActions]);

  return (
    <SettingsSection
      title={t("settings.sections.exportLimits")}
      description={t("settings.sections.exportLimitsDescription")}
      category={category}
    >
      <SettingsGroup title={t("settings.sections.exportLimitsGroup")} headingLevel="h3">
        <SettingsFormRow
          dirty={Boolean(dirtyFields.zip_max_sessions)}
          label={<Label htmlFor="zip_max_sessions">{t("settings.fields.zipMaxSessions")}</Label>}
          control={
            <TypedFormControl
              control={control}
              name="zip_max_sessions"
              type="number"
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("zip_max_sessions"))}
          feedback={{ error: errors.zip_max_sessions?.message }}
        />
        <SettingsFormRow
          dirty={Boolean(dirtyFields.zip_max_media_total_bytes)}
          label={<Label htmlFor="zip_max_media_total_bytes">{t("settings.fields.zipMaxMediaTotalBytes")}</Label>}
          control={
            <TypedFormControl
              control={control}
              name="zip_max_media_total_bytes"
              type="number"
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("zip_max_media_total_bytes", formatBytes))}
          feedback={{
            error: errors.zip_max_media_total_bytes?.message,
            help: `(${formatBytes(Number(currentValues.zip_max_media_total_bytes) || 0)})`,
          }}
        />
        <SettingsFormRow
          dirty={Boolean(dirtyFields.zip_import_max_archive_bytes)}
          label={<Label htmlFor="zip_import_max_archive_bytes">{t("settings.fields.zipImportMaxArchiveBytes")}</Label>}
          control={
            <TypedFormControl
              control={control}
              name="zip_import_max_archive_bytes"
              type="number"
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("zip_import_max_archive_bytes", formatBytes))}
          feedback={{
            error: errors.zip_import_max_archive_bytes?.message,
            help: `(${formatBytes(Number(currentValues.zip_import_max_archive_bytes) || 0)})`,
          }}
        />
        <SettingsFormRow
          dirty={Boolean(dirtyFields.zip_import_max_uncompressed_bytes)}
          label={
            <Label htmlFor="zip_import_max_uncompressed_bytes">
              {t("settings.fields.zipImportMaxUncompressedBytes")}
            </Label>
          }
          control={
            <TypedFormControl
              control={control}
              name="zip_import_max_uncompressed_bytes"
              type="number"
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("zip_import_max_uncompressed_bytes", formatBytes))}
          feedback={{
            error: errors.zip_import_max_uncompressed_bytes?.message,
            help: `(${formatBytes(Number(currentValues.zip_import_max_uncompressed_bytes) || 0)})`,
          }}
        />
        <SettingsFormRow
          dirty={Boolean(dirtyFields.zip_import_max_members)}
          label={<Label htmlFor="zip_import_max_members">{t("settings.fields.zipImportMaxMembers")}</Label>}
          control={
            <TypedFormControl
              control={control}
              name="zip_import_max_members"
              type="number"
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("zip_import_max_members"))}
          feedback={{ error: errors.zip_import_max_members?.message }}
        />
        <SettingsFormRow
          dirty={Boolean(dirtyFields.export_job_retention_seconds)}
          label={<Label htmlFor="export_job_retention_seconds">{t("settings.fields.exportJobRetentionSeconds")}</Label>}
          control={
            <TypedFormControl
              control={control}
              name="export_job_retention_seconds"
              type="number"
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("export_job_retention_seconds"))}
          feedback={{ error: errors.export_job_retention_seconds?.message }}
        />
        <SettingsFormRow
          dirty={Boolean(dirtyFields.export_job_max_archive_bytes)}
          label={<Label htmlFor="export_job_max_archive_bytes">{t("settings.fields.exportJobMaxArchiveBytes")}</Label>}
          control={
            <TypedFormControl
              control={control}
              name="export_job_max_archive_bytes"
              type="number"
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("export_job_max_archive_bytes", formatBytes))}
          feedback={{
            error: errors.export_job_max_archive_bytes?.message,
            help: `(${formatBytes(Number(currentValues.export_job_max_archive_bytes) || 0)})`,
          }}
        />
      </SettingsGroup>
    </SettingsSection>
  );
}

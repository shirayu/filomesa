import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback, useEffect } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import type { AdminSettingsPageFormActions } from "@/components/layout/admin-settings-page-template";
import type { VisualCategory } from "@/constants/visual-categories";
import { AdminMaintenanceSettingsFields } from "@/features/settings/admin/components/AdminMaintenanceSettingsFields";
import { useDefaultHint } from "@/features/settings/admin/hooks/useDefaultHint";
import {
  formValuesFromMaintenanceSettings,
  type MaintenanceExecutionFormData,
  type MaintenanceExecutionSubmitData,
  maintenanceSettingsDefaults,
  maintenanceSettingsFormSchema,
} from "@/features/settings/admin/utils/maintenanceSettingsForm";
import { useUpdateMaintenanceSettings } from "@/hooks/resources/useSettings";
import type { SystemSettingsResponse } from "@/types/api/types.gen";

export function AdminMaintenanceSettingsForm({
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
  const maintenanceMutation = useUpdateMaintenanceSettings();
  const { control, handleSubmit, reset, setValue, watch, formState } = useForm<
    MaintenanceExecutionFormData,
    unknown,
    MaintenanceExecutionSubmitData
  >({
    resolver: zodResolver(maintenanceSettingsFormSchema),
    defaultValues: formValuesFromMaintenanceSettings(settings),
  });
  const { dirtyFields, errors, isDirty, isSubmitting } = formState;
  const defaultHint = useDefaultHint({ watch, setValue }, maintenanceSettingsDefaults);
  const isSaving = isSubmitting || maintenanceMutation.isPending;

  useEffect(() => {
    reset(formValuesFromMaintenanceSettings(settings));
  }, [reset, settings]);

  const onSubmit = useCallback(
    async (data: MaintenanceExecutionSubmitData) => {
      if (!isDirty) return;
      await maintenanceMutation.mutateAsync(data);
      onEditSuccess();
      reset(data);
    },
    [isDirty, maintenanceMutation, onEditSuccess, reset],
  );

  useEffect(() => {
    setPageFormActions({
      isDirty,
      isSaving,
      hasErrors: Object.keys(errors).length > 0,
      onDiscard: () => reset(formValuesFromMaintenanceSettings(settings)),
      onSave: handleSubmit(onSubmit),
    });
  }, [errors, handleSubmit, isDirty, isSaving, onSubmit, reset, setPageFormActions, settings]);

  useEffect(() => () => setPageFormActions(null), [setPageFormActions]);

  return (
    <AdminMaintenanceSettingsFields
      control={control}
      dirtyFields={dirtyFields}
      defaultHint={defaultHint}
      errors={errors}
      category={category}
      t={t}
    />
  );
}

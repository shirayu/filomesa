import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback, useEffect, useMemo } from "react";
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
import { useSynchronizedFormDraft } from "@/hooks/useSynchronizedFormDraft";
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
  const { isPending, mutateAsync } = useUpdateMaintenanceSettings();
  const { control, handleSubmit, reset, getValues, setValue, watch, formState } = useForm<
    MaintenanceExecutionFormData,
    unknown,
    MaintenanceExecutionSubmitData
  >({
    resolver: zodResolver(maintenanceSettingsFormSchema),
    defaultValues: formValuesFromMaintenanceSettings(settings),
  });
  const { dirtyFields, errors, isDirty, isSubmitting } = formState;
  const defaultHint = useDefaultHint({ watch, setValue }, maintenanceSettingsDefaults);
  const isSaving = isSubmitting || isPending;
  const savedValues = useMemo(() => formValuesFromMaintenanceSettings(settings), [settings]);
  const { discard, save } = useSynchronizedFormDraft({ values: savedValues, getValues, reset });

  const onSubmit = useCallback(
    async (data: MaintenanceExecutionSubmitData) => {
      if (!isDirty) return;
      await save(
        () => mutateAsync(data),
        (savedSettings) => formValuesFromMaintenanceSettings(savedSettings),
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
      hasErrors: Object.keys(errors).length > 0,
      onDiscard: discard,
      onSave: handleSubmit(onSubmit),
    });
  }, [discard, errors, handleSubmit, isDirty, isSaving, onSubmit, setPageFormActions]);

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

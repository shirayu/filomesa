import { useCallback, useMemo, useState } from "react";
import type { MediaCleanupPolicySettingsValues } from "@/features/settings/user/components/MediaCleanupPolicySettings";
import { useUpdateMediaCleanupPolicy } from "@/hooks/resources/useSettings";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { zMediaCleanupMode, zSystemMediaCleanupPolicy } from "@/types/api/zod.gen";
import { parseDurationSeconds } from "@/types/semantic-types.gen";

const systemMediaCleanupPolicySchema = zSystemMediaCleanupPolicy.superRefine((value, context) => {
  if (value.mode === "delayed" && value.delayed_seconds == null) {
    context.addIssue({
      code: "custom",
      path: ["delayed_seconds"],
      message: "A delay is required when delayed cleanup is selected",
    });
  }
});

const valuesFromSettings = (settings: SystemSettingsResponse): MediaCleanupPolicySettingsValues => ({
  mode: settings.media_cleanup_policy.mode,
  delayedSeconds: settings.media_cleanup_policy.delayed_seconds ?? null,
});

export const useAdminMediaCleanupPolicyForm = (settings: SystemSettingsResponse, onEditSuccess: () => void) => {
  const initialValues = useMemo(() => valuesFromSettings(settings), [settings]);
  const [baseline, setBaseline] = useState(initialValues);
  const [values, setValues] = useState(initialValues);
  const mutation = useUpdateMediaCleanupPolicy();
  const isDirty = JSON.stringify(values) !== JSON.stringify(baseline);
  const validation = systemMediaCleanupPolicySchema.safeParse({
    mode: values.mode,
    delayed_seconds: values.delayedSeconds,
  });
  const error = validation.success
    ? undefined
    : validation.error.issues.find((issue) => issue.path[0] === "delayed_seconds")?.message;
  const allowedModes = zMediaCleanupMode.options.filter((mode) => mode !== "inherit");

  const adoptSettingsWhenClean = () => {
    if (!isDirty) {
      setBaseline(initialValues);
      setValues(initialValues);
    }
  };
  useAdjustStateOnChange(initialValues, adoptSettingsWhenClean);
  useAdjustStateOnChange(isDirty, adoptSettingsWhenClean);

  const save = useCallback(() => {
    if (!isDirty || !validation.success) return;
    mutation.mutate(
      {
        mode: validation.data.mode,
        delayed_seconds:
          validation.data.delayed_seconds == null ? null : parseDurationSeconds(validation.data.delayed_seconds),
      },
      {
        onSuccess: () => {
          setBaseline(values);
          onEditSuccess();
        },
      },
    );
  }, [isDirty, mutation, onEditSuccess, validation, values]);

  const reset = useCallback(() => setValues(baseline), [baseline]);

  return {
    values,
    setValues,
    allowedModes,
    isDirty,
    isSaving: mutation.isPending,
    hasErrors: !validation.success,
    delayedSecondsError: error,
    save,
    reset,
  };
};

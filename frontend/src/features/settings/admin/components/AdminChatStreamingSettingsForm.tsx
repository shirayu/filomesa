import { zodResolver } from "@hookform/resolvers/zod";
import { useCallback, useEffect, useMemo } from "react";
import { useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import type { z } from "zod";
import type { AdminSettingsPageFormActions } from "@/components/layout/admin-settings-page-template";
import { SettingsFormRow, SettingsGroup, SettingsSection, settingsDefaultShown } from "@/components/layout/body";
import { SURFACE_LAYOUT } from "@/components/layout/layout-tokens";
import { TypedFormControl } from "@/components/ui/form-field";
import { Label } from "@/components/ui/label";
import type { VisualCategory } from "@/constants/visual-categories";
import { useDefaultHint } from "@/features/settings/admin/hooks/useDefaultHint";
import { useUpdateChatStreamingSettings } from "@/hooks/resources/useSettings";
import { useSynchronizedFormDraft } from "@/hooks/useSynchronizedFormDraft";
import type { SystemSettingsResponse } from "@/types/api/types.gen";
import { zChatStreamingSettings } from "@/types/api/zod.gen";

type ChatStreamingFormData = z.input<typeof zChatStreamingSettings>;
const chatStreamingDefaults: ChatStreamingFormData = zChatStreamingSettings.parse({});
type ChatStreamingSubmitData = z.output<typeof zChatStreamingSettings>;

export function AdminChatStreamingSettingsForm({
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
  const { mutateAsync, isPending } = useUpdateChatStreamingSettings();
  const abortPersistTimeoutSeconds = settings.chat_streaming.abort_persist_timeout_seconds;
  const {
    control,
    handleSubmit,
    reset,
    getValues,
    setValue,
    watch,
    formState: { dirtyFields, errors, isDirty, isSubmitting },
  } = useForm<ChatStreamingFormData, unknown, ChatStreamingSubmitData>({
    resolver: zodResolver(zChatStreamingSettings),
    defaultValues: { abort_persist_timeout_seconds: abortPersistTimeoutSeconds },
  });
  const defaultHint = useDefaultHint({ watch, setValue }, chatStreamingDefaults);
  const isSaving = isSubmitting || isPending;
  const savedValues = useMemo(
    () => ({ abort_persist_timeout_seconds: abortPersistTimeoutSeconds }),
    [abortPersistTimeoutSeconds],
  );
  const { discard, save } = useSynchronizedFormDraft({ values: savedValues, getValues, reset });

  const onSubmit = useCallback(
    async (data: ChatStreamingSubmitData) => {
      if (!isDirty) return;
      await save(
        () => mutateAsync(data),
        (savedSettings) => ({
          abort_persist_timeout_seconds: savedSettings.chat_streaming.abort_persist_timeout_seconds,
        }),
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

  const error = errors.abort_persist_timeout_seconds?.message;
  return (
    <SettingsSection title={t("settings.sections.chatStreaming")} category={category}>
      <SettingsGroup title={t("settings.sections.chatStreaming")} headingLevel="h3">
        <SettingsFormRow
          dirty={Boolean(dirtyFields.abort_persist_timeout_seconds)}
          label={
            <Label htmlFor="abort_persist_timeout_seconds">
              {t("settings.fields.chatStreamingAbortPersistTimeoutSeconds")}
            </Label>
          }
          control={
            <TypedFormControl
              control={control}
              name="abort_persist_timeout_seconds"
              type="number"
              rules={{ min: { value: 1, message: t("settings.validation.positiveInteger") } }}
              min={1}
              step={1}
              className={SURFACE_LAYOUT.settingsField.numericControl}
            />
          }
          defaultHint={settingsDefaultShown(defaultHint("abort_persist_timeout_seconds"))}
          feedback={{ error: typeof error === "string" ? error : undefined }}
        />
      </SettingsGroup>
    </SettingsSection>
  );
}

import { useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import type { ZodType } from "zod";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useNotificationActions } from "@/hooks/useNotifications";
import type { UserSetting } from "@/hooks/useUserSetting";

type ValidationErrors = Record<string, string>;
type DirtyFields = Record<string, boolean>;

const stableStringify = (value: unknown): string => JSON.stringify(value);

const isPlainObject = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const collectDirtyFields = (draft: unknown, baseline: unknown, prefix = ""): DirtyFields => {
  if (stableStringify(draft) === stableStringify(baseline)) return {};
  if (!isPlainObject(draft) || !isPlainObject(baseline)) {
    return prefix ? { [prefix]: true } : {};
  }

  const fields: DirtyFields = {};
  const keys = new Set([...Object.keys(draft), ...Object.keys(baseline)]);
  for (const key of keys) {
    const path = prefix ? `${prefix}.${key}` : key;
    Object.assign(fields, collectDirtyFields(draft[key], baseline[key], path));
  }
  return fields;
};

interface UseSettingRegionFormOptions<TDraft extends Record<string, unknown>> {
  setting: UserSetting;
  buildDraft: (setting: UserSetting) => TDraft;
  schema: ZodType;
  save: (draft: TDraft) => Promise<unknown>;
}

export const useSettingRegionForm = <TDraft extends Record<string, unknown>>({
  setting,
  buildDraft,
  schema,
  save,
}: UseSettingRegionFormOptions<TDraft>) => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("settings");
  const { notify } = useNotificationActions();
  const initialDraft = useMemo(() => buildDraft(setting), [buildDraft, setting]);
  const [baseline, setBaseline] = useState(initialDraft);
  const [draft, setDraft] = useState(initialDraft);
  const [isSaving, setIsSaving] = useState(false);
  const isDirty = stableStringify(draft) !== stableStringify(baseline);
  const dirtyFields = useMemo(() => collectDirtyFields(draft, baseline), [draft, baseline]);

  useEffect(() => {
    setBaseline(initialDraft);
    if (!isDirty) {
      setDraft(initialDraft);
    }
  }, [initialDraft, isDirty]);

  const validation = schema.safeParse(draft);
  const validationErrors: ValidationErrors = {};
  if (!validation.success) {
    for (const issue of validation.error.issues) {
      validationErrors[issue.path.join(".")] = issue.message;
    }
  }

  const updateDraft = <K extends keyof TDraft>(key: K, value: TDraft[K]) => {
    setDraft((current) => ({ ...current, [key]: value }));
  };

  const resetDraft = () => {
    setDraft(baseline);
  };

  const handleSave = async () => {
    if (!validation.success) return;
    setIsSaving(true);
    try {
      await save(draft);
      setBaseline(draft);
      notify({ kind: "user-message", level: "success", source: "settings", message: t("userSettings.messages.saved") });
    } catch (error) {
      const operationMessage = t("userSettings.messages.saveError");
      handleError(error, operationMessage);
    } finally {
      setIsSaving(false);
    }
  };

  return {
    draft,
    updateDraft,
    resetDraft,
    handleSave,
    isDirty,
    dirtyFields,
    isFieldDirty: (field: string) => Boolean(dirtyFields[field]),
    isSaving,
    validationErrors,
    hasErrors: Object.keys(validationErrors).length > 0,
  };
};

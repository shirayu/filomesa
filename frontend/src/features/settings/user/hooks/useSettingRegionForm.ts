import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { ZodType } from "zod";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useNotificationActions } from "@/hooks/useNotifications";
import { synchronizeFormDraft } from "@/hooks/useSynchronizedFormDraft";
import type { UserSetting } from "@/hooks/useUserSetting";

type ValidationErrors = Record<string, string>;
type DirtyFields = Record<string, boolean>;
const EMPTY_FIELD_GROUPS: readonly (readonly string[])[] = [];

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

interface UseSettingRegionFormOptions<TDraft extends Record<string, unknown>, TResult> {
  setting: UserSetting;
  buildDraft: (setting: UserSetting) => TDraft;
  schema: ZodType;
  save: (draft: TDraft) => Promise<TResult>;
  savedDraftFromResult: (result: TResult, submitted: TDraft) => TDraft;
  groupedFields?: readonly (readonly string[])[];
  groupedFieldGroups?: readonly (readonly string[])[];
}

export const useSettingRegionForm = <TDraft extends Record<string, unknown>, TResult>({
  setting,
  buildDraft,
  schema,
  save,
  savedDraftFromResult,
  groupedFields = EMPTY_FIELD_GROUPS,
  groupedFieldGroups = EMPTY_FIELD_GROUPS,
}: UseSettingRegionFormOptions<TDraft, TResult>) => {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("settings");
  const { notify } = useNotificationActions();
  const initialDraft = useMemo(() => buildDraft(setting), [buildDraft, setting]);
  const [baseline, setBaseline] = useState(initialDraft);
  const [draft, setDraft] = useState(initialDraft);
  const baselineRef = useRef(initialDraft);
  const draftRef = useRef(initialDraft);
  const latestRef = useRef(initialDraft);
  const pendingLatestRef = useRef<TDraft | null>(null);
  const isSavingRef = useRef(false);
  const [isSaving, setIsSaving] = useState(false);
  const isDirty = stableStringify(draft) !== stableStringify(baseline);
  const dirtyFields = useMemo(() => collectDirtyFields(draft, baseline), [draft, baseline]);

  const applyLatest = useCallback(
    (previous: TDraft, current: TDraft, latest: TDraft) => {
      if (stableStringify(previous) === stableStringify(latest)) return;
      const nextDraft = synchronizeFormDraft(previous, current, latest, groupedFields, groupedFieldGroups);
      baselineRef.current = latest;
      draftRef.current = nextDraft;
      setBaseline(latest);
      setDraft(nextDraft);
    },
    [groupedFieldGroups, groupedFields],
  );

  useEffect(() => {
    if (isSavingRef.current) {
      latestRef.current = initialDraft;
      pendingLatestRef.current = initialDraft;
      return;
    }
    latestRef.current = initialDraft;
    applyLatest(baselineRef.current, draftRef.current, initialDraft);
  }, [applyLatest, initialDraft]);

  const validation = schema.safeParse(draft);
  const validationErrors: ValidationErrors = {};
  if (!validation.success) {
    for (const issue of validation.error.issues) {
      validationErrors[issue.path.join(".")] = issue.message;
    }
  }

  const updateDraft = <K extends keyof TDraft>(key: K, value: TDraft[K]) => {
    const nextDraft = { ...draftRef.current, [key]: value };
    draftRef.current = nextDraft;
    setDraft(nextDraft);
  };

  const resetDraft = () => {
    isSavingRef.current = false;
    pendingLatestRef.current = null;
    baselineRef.current = latestRef.current;
    draftRef.current = latestRef.current;
    setBaseline(latestRef.current);
    setDraft(latestRef.current);
  };

  const handleSave = async () => {
    if (!validation.success) return;
    const submitted = draftRef.current;
    isSavingRef.current = true;
    pendingLatestRef.current = null;
    setIsSaving(true);
    try {
      const result = await save(submitted);
      const savedDraft = savedDraftFromResult(result, submitted);
      const nextDraft = synchronizeFormDraft(
        submitted,
        draftRef.current,
        savedDraft,
        groupedFields,
        groupedFieldGroups,
      );
      baselineRef.current = savedDraft;
      latestRef.current = savedDraft;
      draftRef.current = nextDraft;
      setBaseline(savedDraft);
      setDraft(nextDraft);
      notify({ kind: "user-message", level: "success", source: "settings", message: t("userSettings.messages.saved") });
    } catch (error) {
      const latest = pendingLatestRef.current ?? latestRef.current;
      applyLatest(baselineRef.current, draftRef.current, latest);
      const operationMessage = t("userSettings.messages.saveError");
      handleError(error, operationMessage);
    } finally {
      isSavingRef.current = false;
      pendingLatestRef.current = null;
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

import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { z } from "zod";
import {
  type AdminSettingsPageFormActions,
  AdminSettingsPageTemplate,
} from "@/components/layout/admin-settings-page-template";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES, type VisualCategory } from "@/constants/visual-categories";
import {
  AdminLlmCatalogSettingsSection,
  type LlmCatalogFieldErrors,
  type LlmCatalogFormData,
} from "@/features/settings/admin/components/AdminLlmCatalogSettingsSection";
import { ModelSelectorSettingsSection } from "@/features/settings/admin/components/model-selector/ModelSelectorSettings";
import { useUpdateLlmCatalogSettings, useUpdateModelSelectorSettings } from "@/hooks/resources/useSettings";
import { useLatestRef } from "@/hooks/useLatestRef";
import { usePageTitle } from "@/hooks/usePageTitle";
import type { LiteLlmCatalogSettings, SystemSettingsResponse } from "@/types/api/types.gen";
import { parseDurationSeconds } from "@/types/semantic-types.gen";
import { fromApiSettings, type ModelSelectorSettings, toApiSettings } from "@/utils/modelMeta";

type SaveFailure = "catalog" | "modelSelectorAlone" | "modelSelectorAfterCatalog" | null;

type CatalogPayload = LiteLlmCatalogSettings;
type ModelSelectorPayload = ReturnType<typeof toApiSettings>;

const saveDirtyRegions = async ({
  catalogPayload,
  modelSelectorPayload,
  saveCatalog,
  saveModelSelector,
}: {
  catalogPayload: CatalogPayload | null;
  modelSelectorPayload: ModelSelectorPayload | null;
  saveCatalog: (payload: CatalogPayload) => Promise<void>;
  saveModelSelector: (payload: ModelSelectorPayload) => Promise<void>;
}): Promise<SaveFailure> => {
  let catalogSaved = false;
  if (catalogPayload !== null) {
    try {
      await saveCatalog(catalogPayload);
      catalogSaved = true;
    } catch {
      return "catalog";
    }
  }
  if (modelSelectorPayload === null) return null;
  try {
    await saveModelSelector(modelSelectorPayload);
  } catch {
    return catalogSaved ? "modelSelectorAfterCatalog" : "modelSelectorAlone";
  }
  return null;
};

function SaveFailureMessage({ saveFailure, t }: { saveFailure: SaveFailure; t: (key: string) => string }) {
  if (saveFailure === "catalog") return <>{t("settings.messages.catalogSaveFailed")}</>;
  if (saveFailure === "modelSelectorAlone") return <>{t("settings.messages.modelSelectorSaveFailed")}</>;
  if (saveFailure === "modelSelectorAfterCatalog") return <>{t("settings.messages.catalogSavedModelSelectorFailed")}</>;
  return null;
}

const buildLlmCatalogSchema = (t: (key: string) => string) =>
  z.object({
    fetch_url: z
      .string()
      .min(1, t("settings.edit.llmCatalog.errors.fetchUrlRequired"))
      .refine((value) => {
        try {
          return new URL(value).protocol === "https:";
        } catch {
          return false;
        }
      }, t("settings.edit.llmCatalog.errors.fetchUrlInvalid")),
    ttl_seconds: z
      .number(t("settings.edit.llmCatalog.errors.ttlSecondsInvalid"))
      .int(t("settings.edit.llmCatalog.errors.ttlSecondsInvalid"))
      .min(0, t("settings.edit.llmCatalog.errors.ttlSecondsInvalid")),
  });

const catalogSettingsFromApi = (settings: SystemSettingsResponse): LlmCatalogFormData => ({
  fetch_url: settings.llm_catalog.fetch_url,
  ttl_seconds: Number(settings.llm_catalog.ttl_seconds),
});

const settingsEqual = (left: unknown, right: unknown) => JSON.stringify(left) === JSON.stringify(right);

const cloneModelSelectorSettings = (settings: ModelSelectorSettings): ModelSelectorSettings => ({
  contextWindowOverrides: settings.contextWindowOverrides.map((override) => ({ ...override })),
});

function AdminLlmCatalogForm({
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
  const llmCatalogSchema = useMemo(() => buildLlmCatalogSchema(t), [t]);
  const updateCatalogMutation = useUpdateLlmCatalogSettings();
  const updateModelSelectorMutation = useUpdateModelSelectorSettings();
  const [catalogBaseline, setCatalogBaseline] = useState(() => catalogSettingsFromApi(settings));
  const [catalogDraft, setCatalogDraft] = useState(() => catalogSettingsFromApi(settings));
  const [modelSelectorBaseline, setModelSelectorBaseline] = useState(() => fromApiSettings(settings.model_selector));
  const [modelSelectorDraft, setModelSelectorDraft] = useState(() => fromApiSettings(settings.model_selector));
  const [modelSelectorHasErrors, setModelSelectorHasErrors] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [saveFailure, setSaveFailure] = useState<SaveFailure>(null);

  const catalogDirty = !settingsEqual(catalogDraft, catalogBaseline);
  const modelSelectorDirty = !settingsEqual(modelSelectorDraft, modelSelectorBaseline);
  const catalogDirtyRef = useLatestRef(catalogDirty);
  const modelSelectorDirtyRef = useLatestRef(modelSelectorDirty);
  const catalogDraftRef = useLatestRef(catalogDraft);
  const catalogBaselineRef = useLatestRef(catalogBaseline);
  const modelSelectorDraftRef = useLatestRef(modelSelectorDraft);
  const modelSelectorBaselineRef = useLatestRef(modelSelectorBaseline);

  const catalogValidation = llmCatalogSchema.safeParse(catalogDraft);
  const catalogFieldErrors = catalogValidation.success
    ? {}
    : Object.fromEntries(catalogValidation.error.issues.map((issue) => [String(issue.path[0]), issue.message]));
  const hasErrors = !catalogValidation.success || modelSelectorHasErrors;
  const hasErrorsRef = useLatestRef(hasErrors);

  useEffect(() => {
    const nextCatalogSettings = catalogSettingsFromApi(settings);
    const nextModelSelectorSettings = fromApiSettings(settings.model_selector);

    if (!catalogDirtyRef.current) {
      setCatalogBaseline(nextCatalogSettings);
      setCatalogDraft(nextCatalogSettings);
    }
    if (!modelSelectorDirtyRef.current) {
      setModelSelectorBaseline(nextModelSelectorSettings);
      setModelSelectorDraft(nextModelSelectorSettings);
    }
  }, [settings, catalogDirtyRef, modelSelectorDirtyRef]);

  const applyCatalogSuccess = useCallback((savedSettings: SystemSettingsResponse, payload: LiteLlmCatalogSettings) => {
    const savedCatalog = catalogSettingsFromApi(savedSettings);
    const savedDraft = {
      fetch_url: payload.fetch_url ?? savedCatalog.fetch_url,
      ttl_seconds: Number(payload.ttl_seconds ?? savedCatalog.ttl_seconds),
    };
    setCatalogBaseline(savedDraft);
    setCatalogDraft((current) => (settingsEqual(current, payload) ? savedDraft : current));
  }, []);

  const applyModelSelectorSuccess = useCallback((savedSettings: SystemSettingsResponse) => {
    const savedModelSelector = fromApiSettings(savedSettings.model_selector);
    setModelSelectorBaseline(savedModelSelector);
    setModelSelectorDraft((current) =>
      settingsEqual(current, savedModelSelector) ? cloneModelSelectorSettings(savedModelSelector) : current,
    );
  }, []);

  const saveCatalog = useCallback(
    async (payload: CatalogPayload) => {
      const savedSettings = await updateCatalogMutation.mutateAsync(payload);
      applyCatalogSuccess(savedSettings, payload);
      onEditSuccess();
    },
    [applyCatalogSuccess, onEditSuccess, updateCatalogMutation],
  );

  const saveModelSelector = useCallback(
    async (payload: ModelSelectorPayload) => {
      const savedSettings = await updateModelSelectorMutation.mutateAsync(payload);
      applyModelSelectorSuccess(savedSettings);
      onEditSuccess();
    },
    [applyModelSelectorSuccess, onEditSuccess, updateModelSelectorMutation],
  );

  const handleSave = useCallback(async () => {
    if (hasErrorsRef.current) return;

    const currentCatalogDraft = catalogDraftRef.current;
    const currentModelSelectorDraft = modelSelectorDraftRef.current;
    const currentCatalogDirty = !settingsEqual(currentCatalogDraft, catalogBaselineRef.current);
    const currentModelSelectorDirty = !settingsEqual(currentModelSelectorDraft, modelSelectorBaselineRef.current);
    const catalogPayload = currentCatalogDirty
      ? {
          fetch_url: currentCatalogDraft.fetch_url,
          ttl_seconds: parseDurationSeconds(currentCatalogDraft.ttl_seconds),
        }
      : null;
    const modelSelectorPayload = currentModelSelectorDirty ? toApiSettings(currentModelSelectorDraft) : null;
    if (catalogPayload === null && modelSelectorPayload === null) return;

    setIsSaving(true);
    setSaveFailure(null);
    const nextSaveFailure = await saveDirtyRegions({
      catalogPayload,
      modelSelectorPayload,
      saveCatalog,
      saveModelSelector,
    });
    setSaveFailure(nextSaveFailure);
    setIsSaving(false);
  }, [
    saveCatalog,
    saveModelSelector,
    catalogBaselineRef,
    catalogDraftRef,
    hasErrorsRef,
    modelSelectorBaselineRef,
    modelSelectorDraftRef,
  ]);

  const handleDiscard = useCallback(() => {
    setCatalogDraft(catalogBaselineRef.current);
    setModelSelectorDraft(cloneModelSelectorSettings(modelSelectorBaselineRef.current));
    setSaveFailure(null);
  }, [catalogBaselineRef, modelSelectorBaselineRef]);

  useEffect(() => {
    // biome-ignore lint/nursery/useReactCompiler: publishes form actions to the page header context, an external store for this component
    setPageFormActions({
      isDirty: catalogDirty || modelSelectorDirty,
      isSaving,
      hasErrors,
      onDiscard: handleDiscard,
      onSave: handleSave,
    });
  }, [catalogDirty, handleDiscard, handleSave, hasErrors, isSaving, modelSelectorDirty, setPageFormActions]);

  useEffect(() => () => setPageFormActions(null), [setPageFormActions]);

  return (
    <>
      {saveFailure ? (
        <p role="status" className="mb-4 text-sm text-destructive">
          <SaveFailureMessage saveFailure={saveFailure} t={t} />
        </p>
      ) : null}
      <AdminLlmCatalogSettingsSection
        draft={catalogDraft}
        dirty={catalogDirty}
        errors={catalogFieldErrors as LlmCatalogFieldErrors}
        onChange={setCatalogDraft}
        category={category}
      />
      <ModelSelectorSettingsSection
        dirtyFields={{
          contextWindowOverrides: modelSelectorDraft.contextWindowOverrides.map(
            (override, index) => !settingsEqual(override, modelSelectorBaseline.contextWindowOverrides[index]),
          ),
        }}
        settings={modelSelectorDraft}
        category={category}
        onChange={setModelSelectorDraft}
        onHasErrors={setModelSelectorHasErrors}
        t={t}
      />
    </>
  );
}

export function AdminLlmCatalogPage() {
  const { t } = useTranslation();
  const title = t("settings.sections.llmCatalog");
  usePageTitle(title);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_LLM_CATALOG);
  const tone = VISUAL_CATEGORIES[category].tone;
  const RouteIcon = getRouteDisplayIcon(ROUTES.ADMIN_LLM_CATALOG);

  return (
    <AdminSettingsPageTemplate
      header={{
        title,
        icon: RouteIcon,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
    >
      {({ settings, onEditSuccess, setPageFormActions }) => (
        <AdminLlmCatalogForm
          settings={settings}
          onEditSuccess={onEditSuccess}
          setPageFormActions={setPageFormActions}
          category={category}
        />
      )}
    </AdminSettingsPageTemplate>
  );
}

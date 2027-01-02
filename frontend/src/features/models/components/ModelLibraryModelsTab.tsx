import { useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useNotificationActions } from "@/hooks/useNotifications";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import type { ModelSettingUpdate, UpdateModelUserMetadataRequest } from "@/types/api/types.gen";
import type { ModelAnnotationKey, ModelLabelId } from "@/types/semantic-types.gen";
import { useModelCatalog } from "../hooks/useModelCatalog";
import { useModelLibraryView } from "../hooks/useModelLibraryView";
import { ModelCatalogAlerts } from "./ModelCatalogAlerts";
import { ModelLibraryFilters } from "./ModelLibraryFilters";
import { ModelLibraryTable } from "./ModelLibraryTable";

export const ModelLibraryModelsTab = () => {
  const { t } = useTranslation();
  const { updateModelUserMetadata } = useSettingMutations();
  const { handleError } = useApiErrorHandler("settings");
  const { notify } = useNotificationActions();
  const { viewModel, isLoading, error, refreshCatalog } = useModelCatalog();
  const { filters, setFilters, visibleItems, providerOptions } = useModelLibraryView(
    viewModel.items,
    viewModel.labelDefinitions,
  );
  const [selectedKeys, setSelectedKeys] = useState<Set<ModelAnnotationKey>>(new Set());
  const [bulkLabelId, setBulkLabelId] = useState<ModelLabelId | null>(null);
  const [isBulkSelectionMode, setIsBulkSelectionMode] = useState(false);
  const [annotationOpenKey, setAnnotationOpenKey] = useState<ModelAnnotationKey | null>(null);
  const [isSaving, setIsSaving] = useState(false);

  const handleFiltersChange = (nextFilters: typeof filters) => {
    setSelectedKeys(new Set());
    setFilters(nextFilters);
  };

  const selectedItems = useMemo(
    () => viewModel.items.filter((item) => selectedKeys.has(item.canonicalModelKey)),
    [selectedKeys, viewModel.items],
  );

  const updateAndRefresh = async (body: UpdateModelUserMetadataRequest, successMessage: string): Promise<boolean> => {
    setIsSaving(true);
    try {
      await updateModelUserMetadata(body);
      await refreshCatalog();
      notify({ kind: "user-message", level: "success", source: "settings", message: successMessage });
      return true;
    } catch (error) {
      handleError(error, t("models.library.saveFailed"));
      return false;
    } finally {
      setIsSaving(false);
    }
  };

  const toggleSelected = (key: ModelAnnotationKey, checked: boolean) => {
    setSelectedKeys((current) => {
      const next = new Set(current);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });
  };

  const toggleSelectAll = (checked: boolean) => {
    setSelectedKeys(checked ? new Set(visibleItems.map((item) => item.canonicalModelKey)) : new Set());
  };

  const saveModelAnnotation = async (key: ModelAnnotationKey, preference: ModelSettingUpdate) => {
    setIsSaving(true);
    try {
      await updateModelUserMetadata({ model_preferences: { [key]: preference } });
      await refreshCatalog();
    } catch (error) {
      handleError(error, t("models.library.saveFailed"));
      throw error;
    } finally {
      setIsSaving(false);
    }
  };

  const enterBulkSelectionMode = () => {
    setIsBulkSelectionMode(true);
  };

  const cancelBulkSelectionMode = () => {
    setIsBulkSelectionMode(false);
    setSelectedKeys(new Set());
    setBulkLabelId(null);
  };

  const applyBulkLabel = (mode: "add" | "remove") => {
    if (!bulkLabelId || selectedItems.length === 0) return;
    const updates: Record<string, ModelSettingUpdate> = {};
    for (const item of selectedItems) {
      const currentLabelIds = item.annotation?.label_ids ?? [];
      updates[item.canonicalModelKey] = {
        label_ids:
          mode === "add"
            ? Array.from(new Set([...currentLabelIds, bulkLabelId]))
            : currentLabelIds.filter((labelId) => labelId !== bulkLabelId),
      };
    }
    void updateAndRefresh({ model_preferences: updates }, t("models.library.bulkSaved")).then((saved) => {
      if (saved) cancelBulkSelectionMode();
    });
  };

  return (
    <>
      <ModelCatalogAlerts error={error} partialErrors={viewModel.partialErrors} />

      <ModelLibraryTable
        catalog={{
          items: visibleItems,
          totalCount: viewModel.items.length,
          labelCatalog: { labels: viewModel.labelDefinitions, labelGroups: viewModel.labelGroupDefinitions },
        }}
        isLoading={isLoading}
        onRefresh={() => void refreshCatalog()}
        headerControls={
          <ModelLibraryFilters
            filters={filters}
            labels={viewModel.labelDefinitions}
            providerOptions={providerOptions}
            onFiltersChange={handleFiltersChange}
          />
        }
        bulkSelection={{
          isBulkSelectionMode,
          selectedItemsCount: selectedItems.length,
          selectedKeys,
          bulkLabelId,
          isSaving,
          onBulkLabelChange: setBulkLabelId,
          onApplyBulkLabel: applyBulkLabel,
          onBulkSelectionModeStart: enterBulkSelectionMode,
          onBulkSelectionModeCancel: cancelBulkSelectionMode,
          onToggleSelected: toggleSelected,
          onToggleSelectAll: toggleSelectAll,
        }}
        annotation={{
          annotationOpenKey,
          onAnnotationOpenChange: (key, open) => setAnnotationOpenKey(open ? key : null),
          onSaveAnnotation: saveModelAnnotation,
        }}
      />
    </>
  );
};

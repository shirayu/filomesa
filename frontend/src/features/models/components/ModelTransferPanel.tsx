import { useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useSettingMutations } from "@/hooks/useSettingMutations";
import type {
  ModelAnnotationCopyConflictPolicy,
  ModelAnnotationCopyRequest,
  ModelAnnotationField,
  ModelAnnotationMergeCandidate,
} from "@/types/api/types.gen";
import type { ModelAnnotationKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import { useModelTransfer } from "../hooks/useModelTransfer";
import { type CopyFieldsConfig, MODEL_ANNOTATION_FIELDS, type PendingCopy } from "./ModelTransferCopyConfirm";
import { matchesModelTransferFilter } from "./ModelTransferFilters";
import { getModelTransferListKey } from "./ModelTransferListKey";
import type { ModelTransferPanelProps } from "./ModelTransferPanel.types";
import { ModelTransferPanelDialogs } from "./ModelTransferPanelDialogs";
import { ModelTransferPanelHeader } from "./ModelTransferPanelHeader";
import { ManualCopySection, type TargetPickerState } from "./ModelTransferPanelSections";
import { SavedOnlyAnnotationsSection } from "./ModelTransferSavedOnlySection";

export const ModelTransferPanel = ({
  viewModel,
  isLoading,
  error,
  refreshCatalog,
  mode,
  initialSelection,
  onCopyAnnotationsRequest,
}: ModelTransferPanelProps) => {
  const initialSourceKey = initialSelection?.initialSourceKey;
  const initialTargetKey = initialSelection?.initialTargetKey;
  const { t } = useTranslation();
  const { handleSuccess, handleError } = useApiErrorHandler("settings");
  const { updateModelUserMetadata } = useSettingMutations();
  const { copyAnnotations, isCopying } = useModelTransfer();
  const [pending, setPending] = useState<PendingCopy | null>(null);
  const [pendingDeleteKeys, setPendingDeleteKeys] = useState<ModelAnnotationKey[]>([]);
  const [sourceKey, setSourceKey] = useState<ModelAnnotationKey | null>(initialSourceKey ?? null);
  const [targetFilter, setTargetFilter] = useState("");
  const [savedOnlyFilter, setSavedOnlyFilter] = useState("");
  const [selectedTargetKeys, setSelectedTargetKeys] = useState<Set<ModelAnnotationKey>>(new Set());
  const [isSavedOnlyBulkSelectionMode, setIsSavedOnlyBulkSelectionMode] = useState(false);
  const [selectedSavedOnlyKeys, setSelectedSavedOnlyKeys] = useState<Set<ModelAnnotationKey>>(new Set());
  const [selectedFields, setSelectedFields] = useState<ModelAnnotationField[]>([...MODEL_ANNOTATION_FIELDS]);
  const [conflictPolicy, setConflictPolicy] = useState<ModelAnnotationCopyConflictPolicy>("merge");
  const [isDeleting, setIsDeleting] = useState(false);
  const initialSourceAppliedRef = useRef(false);
  const initialTargetAppliedRef = useRef(false);
  const itemsByKey = useMemo(
    () =>
      new Map<ModelAnnotationKey, ModelCatalogViewItem>(viewModel.items.map((item) => [item.canonicalModelKey, item])),
    [viewModel.items],
  );
  const savedOnlyItems = useMemo(
    () => viewModel.items.filter((item) => !item.available && item.annotation !== null),
    [viewModel.items],
  );
  const visibleSavedOnlyItems = useMemo(
    () => savedOnlyItems.filter((item) => matchesModelTransferFilter(item, savedOnlyFilter)),
    [savedOnlyFilter, savedOnlyItems],
  );
  const annotatedItems = useMemo(() => viewModel.items.filter((item) => item.annotation !== null), [viewModel.items]);
  const suggestionsBySourceKey = useMemo(() => {
    const suggestions = new Map<ModelAnnotationKey, ModelAnnotationMergeCandidate[]>();
    for (const candidate of viewModel.annotationMergeCandidates) {
      const source = candidate.source_canonical_model_key;
      const current = suggestions.get(source) ?? [];
      current.push(candidate);
      suggestions.set(source, current);
    }
    return suggestions;
  }, [viewModel.annotationMergeCandidates]);
  const activeTargetItems = useMemo(
    () =>
      viewModel.items.filter(
        (item) =>
          item.available && item.canonicalModelKey !== sourceKey && matchesModelTransferFilter(item, targetFilter),
      ),
    [sourceKey, targetFilter, viewModel.items],
  );
  const targetListKey = getModelTransferListKey(sourceKey, targetFilter, viewModel.items);
  const selectedTargetItems = useMemo(
    () =>
      Array.from(selectedTargetKeys)
        .map((key) => itemsByKey.get(key))
        .filter(
          (item): item is ModelCatalogViewItem => item?.available === true && item.canonicalModelKey !== sourceKey,
        ),
    [itemsByKey, selectedTargetKeys, sourceKey],
  );
  useEffect(() => {
    if (initialSourceAppliedRef.current || !initialSourceKey || !itemsByKey.has(initialSourceKey)) return;
    setSourceKey(initialSourceKey);
    initialSourceAppliedRef.current = true;
  }, [initialSourceKey, itemsByKey]);

  useEffect(() => {
    const target = initialTargetKey ? itemsByKey.get(initialTargetKey) : undefined;
    if (initialTargetAppliedRef.current || !target?.available || target.canonicalModelKey === sourceKey) return;
    setSelectedTargetKeys(new Set([target.canonicalModelKey]));
    initialTargetAppliedRef.current = true;
  }, [initialTargetKey, itemsByKey, sourceKey]);

  const reviewCopy = (source: ModelCatalogViewItem, targets: ModelCatalogViewItem[]) => {
    if (targets.length === 0) return;
    setPending({
      sourceKey: source.canonicalModelKey,
      targetKeys: targets.map((target) => target.canonicalModelKey),
      sourceName: source.displayName,
      targetNames: targets.map((target) => target.displayName),
    });
  };

  const reviewManualCopy = () => {
    if (!sourceKey || selectedTargetItems.length === 0) return;
    const source = itemsByKey.get(sourceKey);
    if (!source) return;
    reviewCopy(source, selectedTargetItems);
  };

  const navigateToCopyAnnotations = (source: ModelAnnotationKey, target?: ModelAnnotationKey) => {
    onCopyAnnotationsRequest?.(source, target);
  };

  const confirmCopy = async () => {
    if (!pending || selectedFields.length === 0) return;
    const source = itemsByKey.get(pending.sourceKey);
    const body: ModelAnnotationCopyRequest = {
      source_canonical_model_key: pending.sourceKey,
      target_canonical_model_keys: pending.targetKeys,
      source_kind: source?.available === true ? "active" : "isolated",
      fields: selectedFields,
      conflict_policy: conflictPolicy,
    };
    try {
      const result = await copyAnnotations(body);
      if (!result) {
        handleError(null, t("models.transfer.copyFailed"));
        return;
      }
    } catch (caught) {
      handleError(caught, t("models.transfer.copyFailed"));
      return;
    }
    handleSuccess(t("models.transfer.copied"));
    setPending(null);
    setSelectedTargetKeys(new Set());
    setTargetFilter("");
    await refreshCatalog();
  };

  const confirmDelete = async () => {
    if (pendingDeleteKeys.length === 0) return;
    setIsDeleting(true);
    try {
      await updateModelUserMetadata({ delete_model_preference_keys: pendingDeleteKeys });
      handleSuccess(t("models.transfer.deleted"));
      const remainingSelection = new Set(selectedSavedOnlyKeys);
      for (const key of pendingDeleteKeys) remainingSelection.delete(key);
      setSelectedSavedOnlyKeys(remainingSelection);
      if (remainingSelection.size === 0) setIsSavedOnlyBulkSelectionMode(false);
      setPendingDeleteKeys([]);
      await refreshCatalog();
    } catch (caught) {
      handleError(caught, t("models.transfer.deleteFailed"));
    } finally {
      setIsDeleting(false);
    }
  };

  const toggleField = (field: ModelAnnotationField, checked: boolean) => {
    setSelectedFields((current) => {
      if (checked) {
        return current.includes(field) ? current : [...current, field];
      }
      return current.filter((selectedField) => selectedField !== field);
    });
  };

  const toggleTarget = (key: ModelAnnotationKey, checked: boolean) => {
    setSelectedTargetKeys((current) => {
      const next = new Set(current);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });
  };

  const toggleSavedOnly = (key: ModelAnnotationKey, checked: boolean) => {
    setSelectedSavedOnlyKeys((current) => {
      const next = new Set(current);
      if (checked) next.add(key);
      else next.delete(key);
      return next;
    });
  };

  const toggleSavedOnlySelectAll = (checked: boolean) => {
    setSelectedSavedOnlyKeys(
      checked ? new Set(visibleSavedOnlyItems.map((item) => item.canonicalModelKey)) : new Set(),
    );
  };

  const changeSavedOnlyBulkSelectionMode = (enabled: boolean) => {
    setIsSavedOnlyBulkSelectionMode(enabled);
    setSelectedSavedOnlyKeys(new Set());
  };

  const changeSavedOnlyFilter = (value: string) => {
    setSelectedSavedOnlyKeys(new Set());
    setSavedOnlyFilter(value);
  };

  const loadError = error ? (
    <Alert variant="destructive">
      <AlertTitle>{t("models.transfer.loadFailedTitle")}</AlertTitle>
      <AlertDescription>{t("models.transfer.loadFailed")}</AlertDescription>
    </Alert>
  ) : null;

  const targetPicker: TargetPickerState = {
    activeTargetItems,
    selectedTargetKeys,
    selectedTargetCount: selectedTargetItems.length,
    targetFilter,
    targetListKey,
    onTargetFilterChange: setTargetFilter,
    onToggleTarget: toggleTarget,
  };

  const fieldsConfig: CopyFieldsConfig = {
    selectedFields,
    conflictPolicy,
    onFieldToggle: toggleField,
    onConflictPolicyChange: setConflictPolicy,
  };

  return (
    <div className="space-y-5">
      <ModelTransferPanelHeader mode={mode} isLoading={isLoading} onRefresh={() => void refreshCatalog()} t={t} />
      {loadError}
      {mode === "copy" ? (
        <ManualCopySection
          annotatedItems={annotatedItems}
          sourceKey={sourceKey}
          targetPicker={targetPicker}
          fieldsConfig={fieldsConfig}
          onSourceChange={(key) => {
            setSourceKey(key);
            setSelectedTargetKeys(new Set());
          }}
          onReview={reviewManualCopy}
        />
      ) : (
        <SavedOnlyAnnotationsSection
          rows={{
            savedOnlyItems: visibleSavedOnlyItems,
            totalSavedOnlyCount: savedOnlyItems.length,
            suggestionsBySourceKey,
          }}
          search={{ savedOnlyFilter, onSavedOnlyFilterChange: changeSavedOnlyFilter }}
          isLoading={isLoading}
          isDeleting={isDeleting}
          bulkSelection={{
            isBulkSelectionMode: isSavedOnlyBulkSelectionMode,
            selectedSavedOnlyKeys,
            onBulkSelectionModeChange: changeSavedOnlyBulkSelectionMode,
            onToggleSavedOnly: toggleSavedOnly,
            onToggleSavedOnlySelectAll: toggleSavedOnlySelectAll,
          }}
          rowCommands={{
            onCopy: (key) => navigateToCopyAnnotations(key),
            onDelete: setPendingDeleteKeys,
            onReviewSuggestion: (candidate) =>
              navigateToCopyAnnotations(candidate.source_canonical_model_key, candidate.target_canonical_model_key),
          }}
        />
      )}
      <ModelTransferPanelDialogs
        copyDialog={{
          pending,
          fieldsConfig,
          isCopying,
          onCopyConfirm: () => void confirmCopy(),
          onCopyCancel: () => setPending(null),
        }}
        deleteDialog={{
          pendingDeleteKeys,
          isDeleting,
          onDeleteConfirm: () => void confirmDelete(),
          onDeleteCancel: () => setPendingDeleteKeys([]),
        }}
      />
    </div>
  );
};

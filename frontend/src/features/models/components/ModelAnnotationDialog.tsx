import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { ModelSetting, ModelSettingUpdate } from "@/types/api/types.gen";
import { parseErrorResponse } from "@/types/errorResponse";
import type { ModelAnnotationPopoverProps } from "@/types/modelAnnotation";
import type { ModelAnnotationKey, ModelLabelId } from "@/types/semantic-types.gen";
import { useAutoSave } from "../hooks/useAutoSave";
import { ModelAnnotationPanel } from "./ModelAnnotationPanel";

export type { ModelAnnotationSubject } from "@/types/modelAnnotation";

const toEditablePreference = (preference: ModelSetting | null): ModelSettingUpdate => ({
  alias: preference?.alias ?? null,
  notes: preference?.notes ?? "",
  label_ids: preference?.label_ids ?? [],
  favorite: preference?.favorite === true,
});

const formatSaveError = (error: unknown, fallback: string): string => {
  const errorResponse = parseErrorResponse(error);
  if (errorResponse) {
    const detail = errorResponse.detail ? `: ${errorResponse.detail}` : "";
    return `${errorResponse.error_code}${detail}`;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return fallback;
};

const toggleLabelId = (labelIds: ModelLabelId[], labelId: ModelLabelId): ModelLabelId[] => {
  if (!labelIds.includes(labelId)) {
    return [...labelIds, labelId];
  }
  return labelIds.filter((currentLabelId) => currentLabelId !== labelId);
};

export const ModelAnnotationPopover = ({
  open,
  onOpenChange,
  subject,
  persistence,
  children,
}: ModelAnnotationPopoverProps) => {
  const { modelId, modelName, currentPreference, preferenceKey, labelDefinitions, model } = subject;
  const { onSave, onReloadLabelDefinitions } = persistence;
  const { t } = useTranslation();
  const [alias, setAlias] = useState(currentPreference?.alias ?? "");
  const [notes, setNotes] = useState(currentPreference?.notes ?? "");
  const [labelIds, setLabelIds] = useState<ModelLabelId[]>(currentPreference?.label_ids ?? []);
  const [favorite, setFavorite] = useState(currentPreference?.favorite === true);
  const [lastSaved, setLastSaved] = useState<ModelSettingUpdate>(toEditablePreference(currentPreference));
  const [saveStatus, setSaveStatus] = useState<"idle" | "saving" | "saved" | "error">("idle");
  const [saveError, setSaveError] = useState<string | null>(null);
  const [labelReloadStatus, setLabelReloadStatus] = useState<"idle" | "reloading" | "error">("idle");
  // State, not a ref: the comparison below is read during render.
  const [activeSubject, setActiveSubject] = useState<Pick<typeof subject, "modelId">>(subject);
  const activePreferenceKeyRef = useRef<ModelAnnotationKey | null>(preferenceKey ?? null);

  const nextPreference: ModelSettingUpdate = {
    alias: alias.trim() === "" ? null : alias.trim(),
    notes,
    label_ids: labelIds,
    favorite,
  };
  const hasLocalChanges = JSON.stringify(nextPreference) !== JSON.stringify(lastSaved);
  const hasLocalChangesRef = useRef(hasLocalChanges);
  const modelChanged = activeSubject.modelId !== modelId;

  const onSaveRef = useLatestRef(onSave);
  const nextPreferenceRef = useLatestRef(nextPreference);

  useEffect(() => {
    hasLocalChangesRef.current = hasLocalChanges;
  }, [hasLocalChanges]);

  useEffect(() => {
    if (modelChanged) {
      const previousPreferenceKey = activePreferenceKeyRef.current;
      if (hasLocalChangesRef.current) {
        const pendingPreference = nextPreferenceRef.current;
        void Promise.resolve(onSaveRef.current(pendingPreference, previousPreferenceKey ?? undefined)).catch(
          () => undefined,
        );
      }
      // biome-ignore lint/nursery/useReactCompiler: the field reset must follow flushing the previous model's unsaved edits, which is a side effect
      setActiveSubject({ modelId });
      activePreferenceKeyRef.current = preferenceKey ?? null;
    } else if (hasLocalChangesRef.current) {
      return;
    } else {
      activePreferenceKeyRef.current = preferenceKey ?? null;
    }

    const nextSaved = toEditablePreference(currentPreference);
    setAlias(nextSaved.alias ?? "");
    setNotes(nextSaved.notes ?? "");
    setLabelIds(nextSaved.label_ids ?? []);
    setFavorite(nextSaved.favorite === true);
    setLastSaved(nextSaved);
    setSaveError(null);
    if (modelChanged) {
      setSaveStatus("idle");
    }
  }, [currentPreference, modelChanged, modelId, preferenceKey, nextPreferenceRef, onSaveRef]);

  const savePreference = (preference: ModelSettingUpdate): Promise<void> | void => {
    const currentPreferenceKey = activePreferenceKeyRef.current;
    if (currentPreferenceKey) {
      return onSave(preference, currentPreferenceKey);
    }
    return onSave(preference);
  };

  useAutoSave({
    value: nextPreference,
    lastSaved,
    onSave: savePreference,
    onStatusChange: (status) => {
      setSaveStatus(status);
      if (status === "saved") {
        setSaveError(null);
        setLastSaved(nextPreference);
      }
    },
    onError: (error) => setSaveError(formatSaveError(error, t("models.annotation.saveFailedStatus"))),
    enabled: !modelChanged,
  });

  const retrySave = async () => {
    setSaveStatus("saving");
    setSaveError(null);
    try {
      await savePreference(nextPreference);
      setLastSaved(nextPreference);
      setSaveStatus("saved");
    } catch (error) {
      setSaveError(formatSaveError(error, t("models.annotation.saveFailedStatus")));
      setSaveStatus("error");
    }
  };

  const getStatusClassName = (): string => {
    if (saveStatus === "saved") return "text-green-600";
    if (saveStatus === "error") return "text-destructive";
    return "text-muted-foreground";
  };

  const getStatusLabel = (): string => {
    if (saveStatus === "saving") return t("models.annotation.saving");
    if (saveStatus === "saved") return t("models.annotation.savedStatus");
    if (saveStatus === "error") return t("models.annotation.saveFailedStatus");
    return "";
  };

  const statusClassName = getStatusClassName();
  const statusLabel = getStatusLabel();

  const reloadLabelDefinitions = async () => {
    if (!onReloadLabelDefinitions) return;
    setLabelReloadStatus("reloading");
    try {
      await onReloadLabelDefinitions();
      setLabelReloadStatus("idle");
    } catch {
      setLabelReloadStatus("error");
    }
  };

  return (
    <Popover open={open} onOpenChange={onOpenChange}>
      <PopoverTrigger asChild>{children}</PopoverTrigger>
      <PopoverContent
        className="w-[28rem] max-w-[calc(100vw-2rem)] max-h-[var(--radix-popover-content-available-height)] overflow-y-auto p-4"
        align="start"
      >
        <ModelAnnotationPanel
          modelId={modelId}
          modelName={modelName}
          model={model}
          providerInfoQueryEnabled={open}
          fields={{
            alias,
            notes,
            labelIds,
            favorite,
            onAliasChange: setAlias,
            onNotesChange: setNotes,
            onToggleFavorite: () => setFavorite((current) => !current),
            onToggleLabel: (labelId) => setLabelIds((current) => toggleLabelId(current, labelId)),
          }}
          saveState={{
            statusClassName,
            statusLabel,
            saveStatus,
            saveError,
            onRetrySave: () => void retrySave(),
          }}
          labelCatalog={{
            labelDefinitions,
            labelReloadStatus,
            onReloadLabelDefinitions: () => void reloadLabelDefinitions(),
          }}
        />
      </PopoverContent>
    </Popover>
  );
};

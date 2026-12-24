import type { TFunction } from "i18next";
import { Workflow } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { ModalState, PickerModalTemplate } from "@/components/layout/modal-templates";
import { ClearableSearchInput } from "@/components/ui/clearable-search-input";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { useImportWorkflowPreset, useWorkflowPresets } from "@/hooks/api/useWorkflowPresets";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import type { WorkflowPresetSummary } from "@/types/api/types.gen";
import type { WorkflowId, WorkflowPresetId } from "@/types/semantic-types.gen";
import { highlightText } from "@/utils/highlight";
import { splitOnWhitespace } from "@/utils/whitespace";
import { WorkflowPresetEntry } from "./WorkflowPresetEntry";

const getPresetCategoryLabel = (category: string, t: TFunction): string => {
  switch (category) {
    case "ui":
      return t("chat.parameters.workflows.presets.category.ui", { defaultValue: category });
    case "before_stream_start":
      return t("chat.parameters.workflows.presets.category.before_stream_start", { defaultValue: category });
    default:
      return category;
  }
};

interface WorkflowPresetDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onImported: () => void;
  workflows: readonly WorkflowDefinition[];
  updatingWorkflowId: WorkflowId | null;
  canManage: boolean;
  onUpdatePreset: (workflow: WorkflowDefinition, preset: WorkflowPresetSummary) => void;
}

export const WorkflowPresetDialog = ({
  open,
  onOpenChange,
  onImported,
  workflows,
  updatingWorkflowId,
  canManage,
  onUpdatePreset,
}: WorkflowPresetDialogProps) => {
  const { t } = useTranslation();
  const { data, isLoading, isError } = useWorkflowPresets({ enabled: open });
  const [importingId, setImportingId] = useState<WorkflowPresetId | null>(null);
  const [searchQuery, setSearchQuery] = useState("");

  useAdjustStateOnChange(open, () => {
    if (!open) setSearchQuery("");
  });

  const importMutation = useImportWorkflowPreset(() => {
    setImportingId(null);
    onImported();
  });

  const handleImport = (presetId: WorkflowPresetId) => {
    setImportingId(presetId);
    importMutation.mutate(presetId, {
      onError: () => setImportingId(null),
    });
  };

  const presets = data?.presets ?? [];
  const normalizedQuery = searchQuery.trim().toLowerCase();
  const queryTokens = splitOnWhitespace(normalizedQuery);
  const filteredPresets =
    queryTokens.length > 0
      ? presets.filter((preset) => {
          const categoryLabel = getPresetCategoryLabel(preset.category, t);
          const searchableText = [preset.name, preset.description ?? "", preset.category, categoryLabel]
            .join(" ")
            .toLowerCase();
          return queryTokens.every((token) => searchableText.includes(token));
        })
      : presets;

  const grouped = filteredPresets.reduce<Record<string, typeof presets>>((acc, preset) => {
    if (!acc[preset.category]) acc[preset.category] = [];
    acc[preset.category].push(preset);
    return acc;
  }, {});

  return (
    <PickerModalTemplate
      open={open}
      onOpenChange={onOpenChange}
      category="chat"
      icon={Workflow}
      title={t("chat.parameters.workflows.presets.dialogTitle")}
      bodyClassName="overscroll-contain"
    >
      {isLoading && <ModalState variant="loading">{t("chat.parameters.workflows.presets.loading")}</ModalState>}

      {isError && <ModalState variant="error">{t("chat.parameters.workflows.presets.importError")}</ModalState>}

      {!isLoading && !isError && presets.length === 0 && (
        <ModalState variant="empty">{t("chat.parameters.workflows.presets.empty")}</ModalState>
      )}

      {!isLoading && !isError && presets.length > 0 && (
        <div className="mb-3">
          <ClearableSearchInput
            value={searchQuery}
            onValueChange={setSearchQuery}
            placeholder={t("chat.parameters.workflows.presets.searchPlaceholder")}
            aria-label={t("chat.parameters.workflows.presets.searchPlaceholder")}
          />
        </div>
      )}

      {!isLoading && !isError && presets.length > 0 && filteredPresets.length === 0 && (
        <ModalState variant="empty">{t("chat.parameters.workflows.presets.noSearchResults")}</ModalState>
      )}

      {!isLoading &&
        !isError &&
        Object.entries(grouped).map(([category, categoryPresets]) => (
          <section key={category} className="space-y-2.5" aria-labelledby={`workflow-preset-category-${category}`}>
            <h3
              id={`workflow-preset-category-${category}`}
              className="flex items-center gap-2 border-b border-border/70 pb-1.5 text-sm font-semibold text-foreground"
            >
              {highlightText(getPresetCategoryLabel(category, t), searchQuery)}
              <span className="text-xs font-normal text-muted-foreground">{categoryPresets.length}</span>
            </h3>
            <div className="space-y-0">
              {categoryPresets.map((preset) => {
                return (
                  <WorkflowPresetEntry
                    key={preset.preset_id}
                    entry={{
                      preset,
                      installations: workflows.filter(
                        (workflow) => workflow.preset_origin?.preset_id === preset.preset_id,
                      ),
                      canManage,
                      importingId,
                      updatingWorkflowId,
                      searchQuery,
                    }}
                    actions={{ onImport: handleImport, onUpdatePreset }}
                  />
                );
              })}
            </div>
          </section>
        ))}
    </PickerModalTemplate>
  );
};

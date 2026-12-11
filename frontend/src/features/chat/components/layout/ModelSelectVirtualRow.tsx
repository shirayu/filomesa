import { ChevronDown, ChevronRight, NotebookPen } from "lucide-react";
import { useState } from "react";
import { ModelAnnotationPopover } from "@/components/ModelAnnotationPopover";
import { Button } from "@/components/ui/button";
import type { LoadingModels } from "@/hooks/resources/runningModelsFrame";
import type { ModelLabelDefinition, ModelResponse, ModelSetting, ModelSettingUpdate } from "@/types/api/types.gen";
import type { ModelAnnotationKey, ModelLabelId, WireModelId } from "@/types/semantic-types.gen";
import { formatNumber } from "@/utils/formatNumber";
import { getSupportedModelCapabilityKeys, type ModelCapabilityKey } from "@/utils/modelCapabilityPresentation";
import { modelDetailInfoFromChatModel } from "@/utils/modelDetailInfo";
import { CHAT_PERSISTENT_LAYOUT } from "./chat-layout-tokens";
import { ModelSelectItem } from "./ModelSelectItem";
import type { ModelSelectRow } from "./modelSelectRows";

type GroupHeaderRow = Extract<ModelSelectRow, { kind: "group-header" }>;

interface ModelSelectGroupHeaderProps {
  row: GroupHeaderRow;
  onToggleGroup?: (groupKey: string) => void;
  sticky?: boolean;
}

const ModelSelectGroupHeader = ({ row, onToggleGroup, sticky = false }: ModelSelectGroupHeaderProps) => (
  <Button
    type="button"
    variant="ghost"
    className={
      sticky ? CHAT_PERSISTENT_LAYOUT.modelSelectStickyGroupHeader : CHAT_PERSISTENT_LAYOUT.modelSelectGroupHeader
    }
    tabIndex={sticky ? -1 : undefined}
    data-testid="model-select-group-header"
    data-group-key={row.groupKey}
    onClick={() => onToggleGroup?.(row.groupKey)}
  >
    {row.isCollapsed ? (
      <ChevronRight className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
    ) : (
      <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
    )}
    <span className="flex-1">{row.label}</span>
    <span className="font-normal text-muted-foreground">({formatNumber(row.count)})</span>
  </Button>
);

export const ModelSelectStickyGroupHeader = ({
  row,
  onToggleGroup,
}: {
  row: GroupHeaderRow;
  onToggleGroup?: (groupKey: string) => void;
}) => <ModelSelectGroupHeader row={row} onToggleGroup={onToggleGroup} sticky />;

const ModelSelectAnnotationControl = ({
  model,
  modelPref,
  labelDefinitions,
  onSave,
  onReloadLabelDefinitions,
  t,
}: {
  model: ModelResponse;
  modelPref: ModelSetting | null | undefined;
  labelDefinitions: ModelLabelDefinition[];
  onSave: (modelAnnotationKey: ModelAnnotationKey, preference: ModelSettingUpdate) => Promise<void> | void;
  onReloadLabelDefinitions?: () => Promise<void>;
  t: (key: string) => string;
}) => {
  const [open, setOpen] = useState(false);
  return (
    <ModelAnnotationPopover
      open={open}
      onOpenChange={setOpen}
      subject={{
        modelId: model.id,
        modelName: model.name || model.id,
        currentPreference: modelPref ?? null,
        preferenceKey: model.canonical_model_key,
        labelDefinitions,
        model: modelDetailInfoFromChatModel(model),
      }}
      persistence={{
        onSave: (preference, preferenceKey) => onSave(preferenceKey ?? model.canonical_model_key, preference),
        onReloadLabelDefinitions,
      }}
    >
      <Button
        type="button"
        variant="ghost"
        size="icon-sm"
        aria-label={t("models.annotation.button")}
        title={t("models.annotation.button")}
        onPointerDown={(event) => event.stopPropagation()}
        onClick={(event) => event.stopPropagation()}
      >
        <NotebookPen className="h-4 w-4" />
      </Button>
    </ModelAnnotationPopover>
  );
};

export interface ModelSelectVirtualRowProps {
  row: ModelSelectRow;
  display: {
    labelsById: Map<ModelLabelId, ModelLabelDefinition>;
    runningModels: Set<WireModelId>;
    loadingModels: LoadingModels;
    pausedModels: ReadonlySet<WireModelId>;
    lockedModels: Set<WireModelId>;
    capabilitySlotKeys: readonly ModelCapabilityKey[];
    modelFilter: string;
    selectedModel: WireModelId | null;
    isEmptyModelList: boolean;
  };
  annotation: {
    getModelPreference: (modelAnnotationKey: ModelAnnotationKey) => ModelSetting | null | undefined;
    modelLabelDefinitions: ModelLabelDefinition[];
    onSaveModelAnnotation?: (
      modelAnnotationKey: ModelAnnotationKey,
      preference: ModelSettingUpdate,
    ) => Promise<void> | void;
    onReloadLabelDefinitions?: () => Promise<void>;
  };
  actions: {
    onToggleGroup?: (groupKey: string) => void;
    onSelect: (modelId: WireModelId) => void;
    onToggleFavorite: (modelAnnotationKey: ModelAnnotationKey, favorite: boolean) => Promise<void> | void;
    t: (key: string) => string;
  };
}

export const ModelSelectVirtualRow = ({ row, display, annotation, actions }: ModelSelectVirtualRowProps) => {
  const {
    labelsById,
    runningModels,
    loadingModels,
    pausedModels,
    lockedModels,
    capabilitySlotKeys,
    modelFilter,
    selectedModel,
    isEmptyModelList,
  } = display;
  const { getModelPreference, modelLabelDefinitions, onSaveModelAnnotation, onReloadLabelDefinitions } = annotation;
  const { onToggleGroup, onSelect, onToggleFavorite, t } = actions;
  if (row.kind === "group-header") {
    return <ModelSelectGroupHeader row={row} onToggleGroup={onToggleGroup} />;
  }
  if (row.kind === "empty") {
    return (
      <div className="flex flex-col gap-1 px-2 py-2 text-sm text-muted-foreground">
        <span>{isEmptyModelList ? t("chat.models.emptyCatalog") : t("chat.models.filterEmpty")}</span>
      </div>
    );
  }

  const modelPref = getModelPreference(row.model.canonical_model_key);
  return (
    <div data-model-select-row={row.model.id}>
      <ModelSelectItem
        modelInfo={{
          model: row.model,
          modelPref,
          labelsById,
          runningModels,
          startup: loadingModels.get(row.model.id) ?? null,
          isPaused: pausedModels.has(row.model.id),
          isModelLocked: lockedModels.has(row.model.id),
          capabilities: getSupportedModelCapabilityKeys(row.model),
        }}
        t={t}
        display={{
          capabilitySlotKeys,
          filterText: modelFilter,
          isSelected: row.model.id === selectedModel,
        }}
        annotationControl={
          onSaveModelAnnotation ? (
            <ModelSelectAnnotationControl
              model={row.model}
              modelPref={modelPref}
              labelDefinitions={modelLabelDefinitions}
              onSave={onSaveModelAnnotation}
              onReloadLabelDefinitions={onReloadLabelDefinitions}
              t={t}
            />
          ) : null
        }
        onToggleFavorite={
          onSaveModelAnnotation ? (favorite) => onToggleFavorite(row.model.canonical_model_key, favorite) : undefined
        }
        onSelect={onSelect}
      />
    </div>
  );
};

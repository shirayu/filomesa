import type { ReactNode, RefObject } from "react";
import type { LoadingModels } from "@/hooks/resources/runningModelsFrame";
import type {
  ChatModelGroupingMode,
  ModelLabelDefinition,
  ModelResponse,
  ModelSetting,
  ModelSettingUpdate,
} from "@/types/api/types.gen";
import type { ModelAnnotationKey, WireModelId } from "@/types/semantic-types.gen";
import type { ModelGroup } from "@/utils/modelGrouping";
import type { ChatModelViewSettings } from "@/utils/modelMeta";
import type { ModelRunningFilter, ModelSelectorFilterSortState } from "@/utils/modelSelectorView";

export interface ModelSelectStatusProps {
  runningModels: Set<WireModelId>;
  loadingModels?: LoadingModels;
  pausedModels?: ReadonlySet<WireModelId>;
  lockedModels: Set<WireModelId>;
}

export interface ModelSelectDataProps {
  selectedModel: WireModelId | null;
  sortedModels: ModelResponse[];
  visibleModels: ModelResponse[];
  modelStatus: ModelSelectStatusProps;
  modelLabelDefinitions?: ModelLabelDefinition[];
  isLoadingModels: boolean;
  hasCatalogModels?: boolean;
}

export interface ModelSelectFilterViewProps {
  modelFilter: string;
  modelFilterInput: ReactNode;
  hasVisibleMatches: boolean;
}

export interface ModelSelectGroupingViewProps {
  modelGroups?: ModelGroup[];
  groupingMode?: ChatModelGroupingMode;
  isPinMarkedModelsFirst?: boolean;
  collapsedGroups?: Set<string>;
  onToggleGroup?: (groupKey: string) => void;
}

export interface ModelSelectSelectionControlProps {
  openState: boolean;
  handleModelValueChange: (value: WireModelId) => void;
  handleSelectOpenChange: (open: boolean) => void;
  selectTriggerRef: RefObject<HTMLButtonElement | null>;
  allowEmptySelection?: boolean;
}

export interface ModelSelectAnnotationsProps {
  getModelPreference: (modelAnnotationKey: ModelAnnotationKey) => ModelSetting | null | undefined;
  onSaveModelAnnotation?: (
    modelAnnotationKey: ModelAnnotationKey,
    preference: ModelSettingUpdate,
  ) => Promise<void> | void;
  onReloadLabelDefinitions?: () => Promise<void>;
}

export interface ModelSelectProps {
  modelData: ModelSelectDataProps;
  filterView: ModelSelectFilterViewProps;
  groupingView: ModelSelectGroupingViewProps;
  selectionControl: ModelSelectSelectionControlProps;
  annotations: ModelSelectAnnotationsProps;
  contentClassName: string;
  t: (key: string) => string;
}

export interface ModelSelectorStateInput {
  sortedModels: ModelResponse[];
  selectedModel: WireModelId | null;
  runningModels: Set<WireModelId>;
  getModelPreference: (modelAnnotationKey: ModelAnnotationKey) => ModelSetting | null | undefined;
  onSelectModel: (modelId: WireModelId) => void;
  mobileIntegration: { onRegisterModelSelectToggle?: (toggle: () => void) => void; onShowMobilePanel: () => void };
  t: (key: string) => string;
}

export interface ModelSelectorStateResult {
  isModelSelectOpen: boolean;
  isDesktopViewport: boolean;
  modelFilter: string;
  setModelFilter: (value: string) => void;
  isPinMarkedModelsFirstEnabled: boolean;
  setStoredPinMarkedModelsFirst: (enabled: boolean) => void;
  setRunningFilter: (value: ModelRunningFilter) => void;
  currentFilterSortState: ModelSelectorFilterSortState;
  setFilterSortState: (patch: Partial<Omit<ModelSelectorFilterSortState, "version">>) => void;
  modelLabelDefinitions: ModelLabelDefinition[];
  isFilterActive: boolean;
  isSortActive: boolean;
  effectiveSettings: ChatModelViewSettings;
  displayedModels: ModelResponse[];
  filteredModels: ModelResponse[];
  modelFacets: ReturnType<typeof import("@/utils/modelSelectorView").buildModelSelectorFacets>;
  modelGroups: ModelGroup[];
  hasVisibleMatches: boolean;
  groupingModeValueLabel: string;
  groupButtonTitle: string;
  modelFilterInputRef: RefObject<HTMLInputElement | null>;
  mobileSelectTriggerRef: RefObject<HTMLButtonElement | null>;
  desktopSelectTriggerRef: RefObject<HTMLButtonElement | null>;
  collapsedGroups: Set<string>;
  isGroupingActive: boolean;
  areAllExpanded: boolean;
  handleToggleAllCollapse: () => void;
  handleModelValueChange: (modelId: WireModelId) => void;
  handleToggleGroup: (groupKey: string) => void;
  stopModelFilterKeyPropagation: (event: React.KeyboardEvent<HTMLInputElement>) => void;
  handleSelectOpenChange: (open: boolean) => void;
  handleGroupingCycle: () => void;
  handleGroupLongPressStart: () => void;
  handleGroupLongPressEnd: () => void;
}

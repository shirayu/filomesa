import type { ComposerKind } from "@/features/chat/decision/chatModelChoice";
import type {
  ModelAvailability,
  ModelLabelDefinition,
  ModelResponse,
  ModelSetting,
  ModelSettingUpdate,
} from "@/types/api/types.gen";
import type { ModelAnnotationKey, WireModelId } from "@/types/semantic-types.gen";
import type { TranslationFunction } from "@/types/translation";
import type { ModelStateSnapshot } from "./ModelControls";

export type { ModelStateSnapshot };

export interface ChatHeaderModelCatalogStatusProps {
  availability: ModelAvailability | null;
  partialErrors: readonly string[];
  queryError: unknown | null;
  hasReceivedData: boolean;
  canConfigureProviders: boolean;
}

export interface ChatHeaderKindSwitchProps {
  /** Set while a selection of another kind waits for the user to confirm leaving this conversation. */
  pending: { modelId: WireModelId; targetKind: ComposerKind } | null;
  onConfirm: () => void;
  onCancel: () => void;
}

export interface ChatHeaderModelSelectionProps {
  sortedModels: ModelResponse[];
  selectedModel: WireModelId | null;
  runningModels: Set<WireModelId>;
  lockedModels: Set<WireModelId>;
  isLoadingModels: boolean;
  onSelectModel: (modelId: WireModelId) => void;
  kindSwitch?: ChatHeaderKindSwitchProps;
}

export interface ChatHeaderModelAnnotationsProps {
  getModelPreference: (modelAnnotationKey: ModelAnnotationKey) => ModelSetting | null | undefined;
  modelLabelDefinitions: ModelLabelDefinition[];
  onSaveModelAnnotation?: (
    modelAnnotationKey: ModelAnnotationKey,
    preference: ModelSettingUpdate,
  ) => Promise<void> | void;
  onReloadModelLabelDefinitions?: () => Promise<void>;
}

export interface ChatHeaderModelRuntimeControlsProps {
  modelState: ModelStateSnapshot;
  onToggleModelPower: () => void;
  onAcquireModelLease: () => void;
  onReleaseCurrentTabModelLease: () => void;
  onReleaseAllModelLeases: (modelId: WireModelId) => Promise<"released" | "conflict" | "failed">;
  onRefreshModels: () => void;
}

export interface ChatHeaderModelSelectorToggleRegistrationProps {
  onRegisterModelSelectToggle?: (toggle: () => void) => void;
}

export interface ChatHeaderMobilePanelProps {
  isVisible: boolean;
  onShow: () => void;
}

export interface ChatHeaderModelSelectorSlotsProps {
  modelMemoTrigger?: React.ReactNode;
}

export interface ChatHeaderModelSelectorChromeProps {
  toggleRegistration?: ChatHeaderModelSelectorToggleRegistrationProps;
  mobilePanel: ChatHeaderMobilePanelProps;
  slots?: ChatHeaderModelSelectorSlotsProps;
  t: TranslationFunction;
}

export type ChatHeaderModelSelectorProps = {
  modelSelection: ChatHeaderModelSelectionProps;
  modelAnnotations: ChatHeaderModelAnnotationsProps;
  runtimeControls: ChatHeaderModelRuntimeControlsProps;
  catalogStatus: ChatHeaderModelCatalogStatusProps;
  chrome: ChatHeaderModelSelectorChromeProps;
};

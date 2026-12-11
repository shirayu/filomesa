import { Check, Star } from "lucide-react";
import { type MouseEvent, type ReactNode, useState } from "react";
import { ModelLabelChip } from "@/components/ModelLabelDisplay";
import { Button } from "@/components/ui/button";
import type { ModelStartupDetail } from "@/hooks/resources/runningModelsFrame";
import { cn } from "@/lib/utils";
import type { ModelLabelDefinition, ModelResponse, ModelSetting } from "@/types/api/types.gen";
import type { ModelLabelId, WireModelId } from "@/types/semantic-types.gen";
import { highlightText } from "@/utils/highlight";
import type { ModelCapabilityKey } from "@/utils/modelCapabilityPresentation";
import { ModelResourceIndicators, ModelSelectIndicators } from "./ModelSelectItemIndicators";
import { ModelStartupRowStatus, ModelStatusGlyph, type ModelStatusState } from "./ModelStartupStatus";
import { resolveModelStatusState } from "./modelSelectView";

export interface ModelDisplayInfo {
  model: ModelResponse;
  modelPref: ModelSetting | null | undefined;
  labelsById?: Map<ModelLabelId, ModelLabelDefinition>;
  runningModels: Set<WireModelId>;
  startup?: ModelStartupDetail | null;
  /** Upstream inference is paused for this local model; shown instead of running/stopped. */
  isPaused?: boolean;
  isModelLocked?: boolean;
  capabilities?: ModelCapabilityKey[];
}

type ModelSelectItemProps = {
  modelInfo: ModelDisplayInfo;
  t: (key: string) => string;
  display?: {
    capabilitySlotKeys?: readonly ModelCapabilityKey[];
    filterText?: string;
    isSelected?: boolean;
    className?: string;
  };
  onSelect?: (modelId: WireModelId) => void;
  onToggleFavorite?: (favorite: boolean) => Promise<void> | void;
  annotationControl?: ReactNode;
};

const hasModelSelectMetadata = (
  model: ModelResponse,
  capabilities: ModelCapabilityKey[],
  isSelected: boolean,
  annotationControl: ReactNode,
): boolean =>
  isSelected ||
  capabilities.length > 0 ||
  model.estimated_vram_bytes != null ||
  model.context_window_tokens != null ||
  annotationControl != null;

const hasVisibleModelMetadata = (
  model: ModelResponse,
  capabilities: ModelCapabilityKey[],
  isSelected: boolean,
): boolean =>
  isSelected || capabilities.length > 0 || model.estimated_vram_bytes != null || model.context_window_tokens != null;

const ModelSelectItemTitle = ({
  model,
  modelPref,
  isModelLocked,
  statusState,
  startup,
  labels,
  filterText,
  isSelected,
  showFavoriteMarker,
  t,
}: {
  model: ModelResponse;
  modelPref: ModelSetting | null | undefined;
  isModelLocked: boolean;
  statusState: ModelStatusState;
  startup: ModelStartupDetail | null;
  labels: ModelLabelDefinition[];
  filterText: string;
  isSelected: boolean;
  showFavoriteMarker: boolean;
  t: (key: string) => string;
}) => {
  const modelDisplay = modelPref?.alias || (model.name ? `${model.name} (${model.id})` : model.id);
  const compactModelName = modelPref?.alias || model.name || model.id;

  return (
    <span className="flex min-w-0 flex-1 items-start gap-2 md:items-center">
      {showFavoriteMarker ? (
        <span className="flex h-5 w-5 shrink-0 items-center justify-center">
          {modelPref?.favorite && <Star className="h-4 w-4 fill-amber-400 text-amber-500" />}
        </span>
      ) : null}
      {model.supports_model_management && (
        // lint: typography-scale-exempt - status glyph sized to fit the fixed 5x5 icon slot, not body text
        <span className="relative flex h-5 w-5 shrink-0 items-center justify-center text-[13px] leading-none">
          <ModelStatusGlyph state={statusState} t={t} />
          {isModelLocked && (
            <span
              role="img"
              aria-label={t("chat.models.modelLocked")}
              title={t("chat.models.modelLocked")}
              className="absolute -bottom-0.5 -right-0.5 text-[9px] leading-none"
            >
              🔒
            </span>
          )}
        </span>
      )}
      <span
        className="min-w-0 flex-1 space-y-1 break-words whitespace-normal text-sm leading-snug max-md:leading-tight"
        title={modelDisplay}
      >
        <span className="hidden md:block">{highlightText(modelDisplay, filterText)}</span>
        <span
          className={cn(
            "block break-words whitespace-normal text-sm md:hidden",
            isSelected ? "font-semibold" : "font-medium",
          )}
        >
          {highlightText(compactModelName, filterText)}
        </span>
        {startup !== null ? <ModelStartupRowStatus startup={startup} t={t} /> : null}
        {labels.length > 0 ? (
          <span className="flex flex-wrap gap-1">
            {labels.map((label) => (
              <ModelLabelChip key={label.label_id} label={label} />
            ))}
          </span>
        ) : null}
      </span>
    </span>
  );
};

const ModelSelectFavoriteButton = ({
  isFavorite,
  onToggleFavorite,
  t,
}: {
  isFavorite: boolean;
  onToggleFavorite?: (favorite: boolean) => Promise<void> | void;
  t: (key: string) => string;
}) => {
  const [isSaving, setIsSaving] = useState(false);
  const addLabel = t("chat.models.favoriteAdd");
  const removeLabel = t("chat.models.favoriteRemove");
  const label = isFavorite ? removeLabel : addLabel;

  const handleClick = (event: MouseEvent<HTMLButtonElement>) => {
    event.stopPropagation();
    if (!onToggleFavorite || isSaving) return;

    setIsSaving(true);
    void Promise.resolve(onToggleFavorite(!isFavorite))
      // The existing model-annotation save handler reports failures to the user.
      .catch(() => undefined)
      .finally(() => setIsSaving(false));
  };

  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      className="group shrink-0 hover:text-amber-500 focus-visible:text-amber-500"
      aria-label={label}
      aria-pressed={isFavorite}
      title={label}
      disabled={!onToggleFavorite || isSaving}
      onPointerDown={(event) => event.stopPropagation()}
      onClick={handleClick}
    >
      <Star
        className={cn(
          "h-4 w-4 transition-colors group-hover:text-amber-500 group-focus-visible:text-amber-500",
          isFavorite &&
            "fill-amber-400 text-amber-500 group-hover:fill-amber-500 group-hover:text-amber-600 group-focus-visible:fill-amber-500 group-focus-visible:text-amber-600",
        )}
      />
    </Button>
  );
};

export const ModelSelectItem = ({
  modelInfo,
  t,
  display,
  onSelect,
  onToggleFavorite,
  annotationControl,
}: ModelSelectItemProps) => {
  const { capabilitySlotKeys = [], className, filterText = "", isSelected = false } = display ?? {};
  const { model, modelPref, labelsById, runningModels, isModelLocked = false, capabilities = [] } = modelInfo;
  const startup = modelInfo.startup ?? null;
  const statusState = resolveModelStatusState({
    isStarting: startup !== null,
    isPaused: modelInfo.isPaused === true,
    isRunning: runningModels.has(model.id),
  });
  const labels = (modelPref?.label_ids ?? [])
    .map((labelId) => labelsById?.get(labelId))
    .filter((label): label is ModelLabelDefinition => label !== undefined);
  const hasMetadata = hasModelSelectMetadata(model, capabilities, isSelected, annotationControl);
  const hasVisibleMetadata = hasVisibleModelMetadata(model, capabilities, isSelected);

  return (
    <div
      className={cn(
        "relative flex min-h-11 w-full items-stretch rounded-sm outline-none hover:bg-accent hover:text-accent-foreground focus-within:bg-accent focus-within:text-accent-foreground md:min-h-0",
        isSelected && "bg-info text-info-foreground font-medium hover:bg-info/80 focus-within:bg-info/80",
        className,
      )}
    >
      {onToggleFavorite ? (
        <div
          className="relative flex w-9 shrink-0 items-center justify-center"
          data-testid="model-select-favorite-slot"
        >
          <ModelSelectFavoriteButton
            isFavorite={modelPref?.favorite === true}
            onToggleFavorite={onToggleFavorite}
            t={t}
          />
        </div>
      ) : null}
      <button
        type="button"
        className={cn(
          "flex min-w-0 flex-1 cursor-pointer flex-col items-stretch gap-1 rounded-sm py-1 pr-2 text-left outline-none max-md:gap-0 md:flex-row md:items-center md:gap-2 md:py-2",
          onToggleFavorite ? "pl-0" : "pl-2",
          annotationControl && "max-md:pr-11",
        )}
        onClick={() => onSelect?.(model.id)}
      >
        <ModelSelectItemTitle
          model={model}
          modelPref={modelPref}
          isModelLocked={isModelLocked}
          statusState={statusState}
          startup={startup}
          labels={labels}
          filterText={filterText}
          isSelected={isSelected}
          showFavoriteMarker={!onToggleFavorite}
          t={t}
        />
        {hasMetadata ? (
          <span
            className={cn(
              "flex items-center justify-end gap-1 md:min-h-0 md:gap-2 md:shrink-0",
              hasVisibleMetadata && "min-h-7",
              "pr-0",
            )}
          >
            {isSelected && (
              <span className="flex h-5 w-5 shrink-0 items-center justify-center">
                <Check className="h-3.5 w-3.5 text-info-foreground" />
              </span>
            )}
            <ModelSelectIndicators capabilities={capabilities} capabilitySlotKeys={capabilitySlotKeys} t={t} />
            <ModelResourceIndicators model={model} t={t} />
          </span>
        ) : (
          <span className="sr-only">
            <ModelResourceIndicators model={model} t={t} />
          </span>
        )}
      </button>
      {annotationControl ? (
        <div className="absolute bottom-0 right-1 z-10 flex items-center md:static md:shrink-0 md:py-1.5 md:pr-1.5">
          {annotationControl}
        </div>
      ) : null}
    </div>
  );
};

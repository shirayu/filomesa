import { AlertTriangle, Lock, RefreshCw, Unlock } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Switch } from "@/components/ui/switch";
import type { ModelLeaseOwnershipState } from "@/hooks/resources/modelControlContext";
import type { ModelStartupDetail } from "@/hooks/resources/runningModelsFrame";
import type { ModelLeaseProviderFailureState } from "@/types/api/types.gen";
import type { WireModelId } from "@/types/semantic-types.gen";
import { ModelStartupElapsedTimer } from "./ModelStartupStatus";

export interface ModelStateSnapshot {
  isOn: boolean;
  isLocked: boolean;
  ownershipState?: ModelLeaseOwnershipState;
  isLoading: boolean;
  providerFailureState: ModelLeaseProviderFailureState | null;
}

const PROVIDER_FAILURE_STATE_OPTIONS: Record<ModelLeaseProviderFailureState, { labelKey: string }> = {
  healthy: { labelKey: "chat.models.providerFailure.healthy" },
  "load-failed": { labelKey: "chat.models.providerFailure.loadFailed" },
  "keep-alive-failed": { labelKey: "chat.models.providerFailure.keepAliveFailed" },
  "unload-failed": { labelKey: "chat.models.providerFailure.unloadFailed" },
  "retry-pending": { labelKey: "chat.models.providerFailure.retryPending" },
  unavailable: { labelKey: "chat.models.providerFailure.unavailable" },
};

export interface ModelRuntimeControlsProps {
  modelState: ModelStateSnapshot;
  onToggleModelPower: () => void;
  onAcquireModelLease: () => void;
  onReleaseCurrentTabModelLease: () => void;
  onRequestReleaseAllModelLeases: () => void;
  onRefreshModels: () => void;
}

const ownershipActionLabel = (ownershipState: ModelLeaseOwnershipState, t: (key: string) => string): string => {
  switch (ownershipState) {
    case "unlocked":
      return t("chat.models.lockTooltip");
    case "owned-by-current-tab":
      return t("chat.models.unlockTooltip");
    case "owned-by-other-tabs":
    case "owned-by-current-and-other-tabs":
      return t("chat.models.releaseAllTooltip");
  }
};

type ModelControlsProps = {
  selectedModel: WireModelId | null;
  supportsModelManagement: boolean;
  isLoadingModels: boolean;
  runtimeControls: ModelRuntimeControlsProps;
  t: (key: string) => string;
  modelMemoTrigger?: ReactNode;
  startup?: ModelStartupDetail;
};

export const ModelControls = ({
  modelMemoTrigger,
  runtimeControls,
  selectedModel,
  isLoadingModels,
  t,
  supportsModelManagement,
  startup,
}: ModelControlsProps) => {
  const {
    modelState,
    onToggleModelPower,
    onAcquireModelLease,
    onReleaseCurrentTabModelLease,
    onRequestReleaseAllModelLeases,
    onRefreshModels,
  } = runtimeControls;
  const ownershipState = modelState.ownershipState ?? (modelState.isLocked ? "owned-by-current-tab" : "unlocked");
  const lockAction = {
    unlocked: { icon: <Lock className="h-4 w-4" />, onClick: onAcquireModelLease },
    "owned-by-current-tab": {
      icon: <Unlock className="h-4 w-4 text-orange-500" />,
      onClick: onReleaseCurrentTabModelLease,
    },
    "owned-by-other-tabs": {
      icon: <Unlock className="h-4 w-4 text-orange-500" />,
      onClick: onRequestReleaseAllModelLeases,
    },
    "owned-by-current-and-other-tabs": {
      icon: <Unlock className="h-4 w-4 text-orange-500" />,
      onClick: onRequestReleaseAllModelLeases,
    },
  }[ownershipState];
  const actionLabel = ownershipActionLabel(ownershipState, t);
  const hasProviderFailure = modelState.providerFailureState !== null && modelState.providerFailureState !== "healthy";

  return (
    <div className="flex flex-wrap items-center justify-end gap-2">
      {modelMemoTrigger ?? null}
      {supportsModelManagement && hasProviderFailure && modelState.providerFailureState !== null && (
        <span
          role="img"
          title={t(PROVIDER_FAILURE_STATE_OPTIONS[modelState.providerFailureState].labelKey)}
          aria-label={t(PROVIDER_FAILURE_STATE_OPTIONS[modelState.providerFailureState].labelKey)}
          className="flex h-6 w-6 items-center justify-center"
        >
          <AlertTriangle className="h-4 w-4 text-destructive" />
        </span>
      )}
      {supportsModelManagement && (
        <>
          <div data-testid="model-power-control" className="relative flex flex-col items-center">
            <Switch
              checked={modelState.isOn}
              onCheckedChange={onToggleModelPower}
              disabled={!selectedModel || modelState.isLoading || modelState.isLocked}
              loading={modelState.isLoading}
              locked={modelState.isLocked}
              title={t("chat.models.power")}
            />
            {startup && selectedModel ? (
              <ModelStartupElapsedTimer modelId={selectedModel} startup={startup} t={t} />
            ) : null}
          </div>
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={lockAction.onClick}
            disabled={!selectedModel || (!modelState.isOn && !modelState.isLocked)}
            title={actionLabel}
            aria-label={actionLabel}
            className={!modelState.isOn && !modelState.isLocked ? "opacity-50" : undefined}
          >
            {lockAction.icon}
          </Button>
        </>
      )}
      <Button
        variant="ghost"
        size="icon"
        onClick={onRefreshModels}
        disabled={isLoadingModels}
        title={t("chat.models.refresh")}
        className="min-w-[2.25rem]"
      >
        <RefreshCw className={`h-4 w-4 ${isLoadingModels ? "animate-spin" : ""}`} />
      </Button>
    </div>
  );
};

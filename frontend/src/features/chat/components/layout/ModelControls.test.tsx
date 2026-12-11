import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { ModelControls, type ModelRuntimeControlsProps } from "./ModelControls";

const selectedModel = trustedWireModelId("test-model");

const renderControls = (modelState: ModelRuntimeControlsProps["modelState"]) => {
  const onAcquireModelLease = vi.fn();
  const onReleaseCurrentTabModelLease = vi.fn();
  const onRequestReleaseAllModelLeases = vi.fn();
  render(
    <ModelControls
      selectedModel={selectedModel}
      supportsModelManagement
      isLoadingModels={false}
      runtimeControls={{
        modelState,
        onToggleModelPower: vi.fn(),
        onAcquireModelLease,
        onReleaseCurrentTabModelLease,
        onRequestReleaseAllModelLeases,
        onRefreshModels: vi.fn(),
      }}
      t={(key) => key}
    />,
  );

  return {
    lockButton: screen.getByTitle(
      modelState.ownershipState === "owned-by-other-tabs" ||
        modelState.ownershipState === "owned-by-current-and-other-tabs"
        ? "chat.models.releaseAllTooltip"
        : modelState.isLocked
          ? "chat.models.unlockTooltip"
          : "chat.models.lockTooltip",
    ),
    onAcquireModelLease,
    onReleaseCurrentTabModelLease,
    onRequestReleaseAllModelLeases,
  };
};

describe("ModelControls lease action gate", () => {
  it.each([
    {
      name: "stopped and unlocked",
      modelState: {
        isOn: false,
        isLocked: false,
        ownershipState: "unlocked" as const,
        isLoading: false,
        providerFailureState: null,
      },
      disabled: true,
    },
    {
      name: "running and unlocked",
      modelState: {
        isOn: true,
        isLocked: false,
        ownershipState: "unlocked" as const,
        isLoading: false,
        providerFailureState: null,
      },
      disabled: false,
    },
    {
      name: "stopped with an active lease",
      modelState: {
        isOn: false,
        isLocked: true,
        ownershipState: "owned-by-current-tab" as const,
        isLoading: false,
        providerFailureState: null,
      },
      disabled: false,
      action: "current",
    },
    {
      name: "running with an active lease",
      modelState: {
        isOn: true,
        isLocked: true,
        ownershipState: "owned-by-current-tab" as const,
        isLoading: false,
        providerFailureState: null,
      },
      disabled: false,
      action: "current",
    },
  ])("keeps the lease action gate correct when the model is $name", ({ modelState, disabled, action }) => {
    const { lockButton, onAcquireModelLease, onReleaseCurrentTabModelLease } = renderControls(modelState);

    if (disabled) {
      expect(lockButton).toBeDisabled();
    } else {
      expect(lockButton).toBeEnabled();
    }

    if (!disabled) {
      fireEvent.click(lockButton);
      if (action === "current") {
        expect(onReleaseCurrentTabModelLease).toHaveBeenCalledOnce();
      } else {
        expect(onAcquireModelLease).toHaveBeenCalledOnce();
      }
    }
  });
});

it.each(["owned-by-other-tabs", "owned-by-current-and-other-tabs"] as const)(
  "requests release-all for %s ownership",
  (ownershipState) => {
    const { lockButton, onAcquireModelLease, onReleaseCurrentTabModelLease, onRequestReleaseAllModelLeases } =
      renderControls({ isOn: true, isLocked: true, ownershipState, isLoading: false, providerFailureState: null });

    fireEvent.click(lockButton);

    expect(onRequestReleaseAllModelLeases).toHaveBeenCalledOnce();
    expect(onAcquireModelLease).not.toHaveBeenCalled();
    expect(onReleaseCurrentTabModelLease).not.toHaveBeenCalled();
  },
);

describe("ModelControls provider failure projection", () => {
  it.each([
    ["load-failed", "chat.models.providerFailure.loadFailed"],
    ["keep-alive-failed", "chat.models.providerFailure.keepAliveFailed"],
    ["unload-failed", "chat.models.providerFailure.unloadFailed"],
    ["retry-pending", "chat.models.providerFailure.retryPending"],
    ["unavailable", "chat.models.providerFailure.unavailable"],
  ] as const)("renders a failure badge for %s", (providerFailureState, expectedTitle) => {
    renderControls({ isOn: true, isLocked: false, isLoading: false, providerFailureState });

    expect(screen.getByTitle(expectedTitle)).toBeInTheDocument();
  });

  it("renders no failure badge when the state is healthy", () => {
    renderControls({ isOn: true, isLocked: false, isLoading: false, providerFailureState: "healthy" });

    expect(screen.queryByTitle("chat.models.providerFailure.healthy")).not.toBeInTheDocument();
  });

  it("renders no failure badge when there is no failure projection", () => {
    renderControls({ isOn: true, isLocked: false, isLoading: false, providerFailureState: null });

    expect(screen.queryByTitle(/chat\.models\.providerFailure\./)).not.toBeInTheDocument();
  });
});

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { LoadingModels } from "@/hooks/resources/runningModelsFrame";
import { createTestTranslator } from "@/test/utils/translation";
import { trustedModelAnnotationKey, trustedModelMatchKey, trustedWireModelId } from "@/types/semantic-types.gen";
import { ChatHeaderModelSelector } from "./ChatHeaderModelSelector";
import type { ChatHeaderModelSelectorProps } from "./ChatHeaderModelSelector.types";

const loading = vi.hoisted((): { current: LoadingModels } => ({ current: new Map() }));

vi.mock("@/hooks/resources/useRunningModels", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/hooks/resources/useRunningModels")>()),
  useLoadingModels: () => loading.current,
  useLoadingElapsedMs: () => 7000,
}));
vi.mock("./ModelCatalogStatus", () => ({ ModelCatalogStatus: () => <div data-testid="catalog-status" /> }));
vi.mock("./ModelSelect", () => ({
  ModelSelect: ({ modelData }: { modelData: { modelStatus: { loadingModels?: LoadingModels } } }) => (
    <div data-testid="model-select" data-loading={[...(modelData.modelStatus.loadingModels?.keys() ?? [])].join(",")} />
  ),
}));

const id = trustedWireModelId("m1");
const other = trustedWireModelId("m2");

const makeProps = (mobileVisible: boolean, selected = id, isLoading = false): ChatHeaderModelSelectorProps => ({
  modelSelection: {
    sortedModels: [id, other].map((modelId) => ({
      id: modelId,
      name: modelId,
      created: 0,
      object: "model",
      owned_by: "test",
      canonical_model_key: trustedModelAnnotationKey(`mk1:${modelId}:aaaaaaaa`),
      model_match_key: trustedModelMatchKey(`mm1:${modelId}`),
      supports_model_management: true,
    })),
    selectedModel: selected,
    isLoadingModels: false,
    onSelectModel: vi.fn(),
    runningModels: new Set(),
    lockedModels: new Set(),
  },
  modelAnnotations: { getModelPreference: () => null, modelLabelDefinitions: [] },
  runtimeControls: {
    modelState: {
      isOn: false,
      isLocked: false,
      ownershipState: "unlocked",
      isLoading,
      providerFailureState: null,
    },
    onToggleModelPower: vi.fn(),
    onAcquireModelLease: vi.fn(),
    onReleaseCurrentTabModelLease: vi.fn(),
    onReleaseAllModelLeases: vi.fn().mockResolvedValue("released"),
    onRefreshModels: vi.fn(),
  },
  catalogStatus: {
    availability: "available",
    partialErrors: [],
    queryError: null,
    hasReceivedData: true,
    canConfigureProviders: false,
  },
  chrome: {
    mobilePanel: { isVisible: mobileVisible, onShow: vi.fn() },
    slots: { modelMemoTrigger: null },
    t: createTestTranslator({ "chat.models.startupElapsed": "Observed {{time}}" }),
  },
});

describe("ChatHeaderModelSelector startup timer", () => {
  beforeEach(() => {
    window.localStorage.clear();
    loading.current = new Map();
  });

  it("renders only the selected model's elapsed timer directly under each power switch", () => {
    loading.current = new Map([[id, { progressFraction: 0.5, message: "warming" }]]);
    render(<ChatHeaderModelSelector {...makeProps(true)} />);
    const timers = screen.getAllByTestId("model-startup-elapsed");
    expect(timers).toHaveLength(2);
    for (const timer of timers) {
      expect(timer).toHaveTextContent("Observed 00:07");
      const powerControl = timer.closest("[data-testid='model-power-control']");
      expect(powerControl?.querySelector("[role='switch']")).toBeInTheDocument();
      expect(powerControl?.className).toContain("flex-col");
      expect(timer).not.toHaveTextContent("warming");
      expect(powerControl?.querySelector("[role='status']")).toHaveTextContent("chat.models.statusStarting: warming");
      expect(powerControl?.querySelector("[role='progressbar'], [data-testid='model-startup-bar']")).toBeNull();
    }
    expect(screen.getAllByTestId("model-select")[0]).toHaveAttribute("data-loading", "m1");
  });

  it("leaves no startup slot when another model is starting or nothing is", () => {
    loading.current = new Map([[other, { progressFraction: 0.5, message: null }]]);
    const { unmount } = render(<ChatHeaderModelSelector {...makeProps(true)} />);
    expect(screen.queryByTestId("model-startup-elapsed")).not.toBeInTheDocument();
    unmount();
    loading.current = new Map();
    render(<ChatHeaderModelSelector {...makeProps(false)} />);
    expect(screen.queryByTestId("model-startup-elapsed")).not.toBeInTheDocument();
  });

  it("keeps API loading on the switch separate from the startup timer", () => {
    loading.current = new Map([[id, { progressFraction: null, message: null }]]);
    const { rerender } = render(<ChatHeaderModelSelector {...makeProps(true)} />);
    expect(screen.getAllByTestId("model-startup-elapsed")).toHaveLength(2);
    expect(screen.getAllByRole("switch")).toHaveLength(2);
    expect(
      screen.getAllByRole("switch").every((powerSwitch) => powerSwitch.querySelector(".animate-spin") === null),
    ).toBe(true);

    loading.current = new Map();
    rerender(<ChatHeaderModelSelector {...makeProps(true, id, true)} />);
    expect(screen.queryByTestId("model-startup-elapsed")).not.toBeInTheDocument();
    expect(
      screen.getAllByRole("switch").every((powerSwitch) => powerSwitch.querySelector(".animate-spin") !== null),
    ).toBe(true);
  });
});

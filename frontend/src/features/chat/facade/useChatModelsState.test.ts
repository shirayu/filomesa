import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { DEFAULT_MODEL_STATE } from "@/hooks/resources/modelControlContext";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { useChatModelsState } from "./useChatModelsState";

const ownedByCurrentTabModelId = trustedWireModelId("owned-by-current-tab-model");
const ownedByOtherTabsModelId = trustedWireModelId("owned-by-other-tabs-model");
const unlockedModelId = trustedWireModelId("unlocked-model");

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({
    availableModels: [
      { id: ownedByCurrentTabModelId, name: "owned-by-current-tab-model" },
      { id: ownedByOtherTabsModelId, name: "owned-by-other-tabs-model" },
      { id: unlockedModelId, name: "unlocked-model" },
    ],
    decisionModels: [
      { id: trustedWireModelId("dec-b"), name: "Zeta decider" },
      { id: trustedWireModelId("dec-a"), name: "Alpha decider" },
    ],
    selectedModel: null,
    isLoadingModels: false,
    selectModel: vi.fn(),
    runningModels: new Set(),
    refreshModels: vi.fn(),
  }),
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({
    getModelState: (modelId: string) => {
      if (modelId === ownedByCurrentTabModelId) {
        return { ...DEFAULT_MODEL_STATE, ownershipState: "owned-by-current-tab", isLocked: true };
      }
      if (modelId === ownedByOtherTabsModelId) {
        return { ...DEFAULT_MODEL_STATE, ownershipState: "owned-by-other-tabs", isLocked: true };
      }
      return DEFAULT_MODEL_STATE;
    },
    toggleModelPower: vi.fn(),
    acquireModelLease: vi.fn(),
    releaseCurrentTabModelLease: vi.fn(),
    releaseAllModelLeases: vi.fn(),
    syncWithRunningModels: vi.fn(),
  }),
}));

describe("useChatModelsState lockedModels", () => {
  it("includes a model that is leased solely by the current tab", () => {
    const { result } = renderHook(() => useChatModelsState());

    expect(result.current.lockedModels.has(ownedByCurrentTabModelId)).toBe(true);
  });

  it("includes a model that is leased by another tab", () => {
    const { result } = renderHook(() => useChatModelsState());

    expect(result.current.lockedModels.has(ownedByOtherTabsModelId)).toBe(true);
  });

  it("excludes a model with no lease", () => {
    const { result } = renderHook(() => useChatModelsState());

    expect(result.current.lockedModels.has(unlockedModelId)).toBe(false);
  });
});

describe("useChatModelsState decision candidates", () => {
  it("keeps chat candidates free of decision models and sorts the decision candidates by name", () => {
    const { result } = renderHook(() => useChatModelsState());

    expect(result.current.sortedModels.map((model) => model.id)).not.toContain("dec-a");
    expect(result.current.sortedDecisionModels.map((model) => model.id)).toEqual(["dec-a", "dec-b"]);
  });
});

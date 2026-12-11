import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ComponentProps } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestTranslator } from "@/test/utils/translation";
import type { ModelResponse, ModelSetting, ModelSettingUpdate } from "@/types/api/types.gen";
import {
  type ModelAnnotationKey,
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedWireModelId,
  type WireModelId,
} from "@/types/semantic-types.gen";
import { ChatHeaderModelSelector } from "./ChatHeaderModelSelector";
import type { ChatHeaderModelSelectorProps } from "./ChatHeaderModelSelector.types";
import type { ModelSelect } from "./ModelSelect";

type ModelSelectMockProps = ComponentProps<typeof ModelSelect>;

vi.mock("./ModelControls", () => ({ ModelControls: () => null }));
vi.mock("./ModelCatalogStatus", () => ({ ModelCatalogStatus: () => null }));
vi.mock("./ModelSelect", () => ({
  ModelSelect: ({ selectionControl, modelData, annotations, filterView }: ModelSelectMockProps) => {
    const { openState, handleSelectOpenChange } = selectionControl;
    const { sortedModels } = modelData;
    const { getModelPreference, onSaveModelAnnotation } = annotations;
    return (
      <div>
        <button type="button" data-testid="mock-open-change" onClick={() => handleSelectOpenChange(!openState)} />
        {filterView.modelFilterInput}
        {openState
          ? sortedModels.map((model) => {
              const preference = getModelPreference(model.canonical_model_key);
              return (
                <div key={model.id} data-testid="mock-model-row">
                  <button
                    type="button"
                    data-testid={`mock-favorite-toggle-${model.id}`}
                    onClick={() =>
                      void onSaveModelAnnotation?.(model.canonical_model_key, { favorite: !preference?.favorite })
                    }
                  />
                  <span>{model.id}</span>
                </div>
              );
            })
          : null}
      </div>
    );
  },
}));

const setupMatchMedia = () => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query) => ({
      matches: true,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
};

const models: ModelResponse[] = [
  {
    id: trustedWireModelId("model-1"),
    name: "Model 1",
    created: 1,
    object: "model",
    owned_by: "test",
    canonical_model_key: trustedModelAnnotationKey("mk1:model-1:aaaaaaaa"),
    model_match_key: trustedModelMatchKey("mm1:model-1"),
  },
  {
    id: trustedWireModelId("model-2"),
    name: "Model 2",
    created: 1,
    object: "model",
    owned_by: "test",
    canonical_model_key: trustedModelAnnotationKey("mk1:model-2:aaaaaaaa"),
    model_match_key: trustedModelMatchKey("mm1:model-2"),
  },
];

const defaultProps: ChatHeaderModelSelectorProps = {
  modelSelection: {
    sortedModels: models,
    selectedModel: trustedWireModelId("model-1"),
    isLoadingModels: false,
    onSelectModel: vi.fn(),
    runningModels: new Set<WireModelId>(),
    lockedModels: new Set<WireModelId>(),
  },
  modelAnnotations: {
    getModelPreference: (_key: ModelAnnotationKey): ModelSetting | null => null,
    modelLabelDefinitions: [],
  },
  runtimeControls: {
    modelState: {
      isOn: true,
      isLocked: false,
      ownershipState: "unlocked",
      isLoading: false,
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
    mobilePanel: { isVisible: false, onShow: vi.fn() },
    slots: { modelMemoTrigger: null },
    t: createTestTranslator(),
  },
};

describe("ChatHeaderModelSelector favorite pin behavior", () => {
  beforeEach(() => {
    window.localStorage.clear();
  });

  it("keeps pinned order stable while open and reorders after closing", async () => {
    setupMatchMedia();
    let model2IsFavorite = true;
    const props: ChatHeaderModelSelectorProps = {
      ...defaultProps,
      modelAnnotations: {
        ...defaultProps.modelAnnotations,
        getModelPreference: (key) =>
          key === models[1].canonical_model_key ? { favorite: model2IsFavorite, notes: "" } : null,
        onSaveModelAnnotation: (key: ModelAnnotationKey, update: ModelSettingUpdate) => {
          if (key === models[1].canonical_model_key) model2IsFavorite = update.favorite === true;
        },
      },
    };
    const { rerender } = render(<ChatHeaderModelSelector {...props} />);
    const openButton = screen.getByTestId("mock-open-change");
    fireEvent.click(openButton);
    fireEvent.click(await screen.findByRole("button", { name: "chat.models.pinMarkedFirst" }));

    const getRowIds = () => screen.getAllByTestId("mock-model-row").map((row) => row.textContent);
    await waitFor(() => expect(getRowIds()).toEqual(["model-2", "model-1"]));
    fireEvent.click(screen.getByTestId("mock-favorite-toggle-model-2"));
    rerender(<ChatHeaderModelSelector {...props} />);
    await waitFor(() => expect(getRowIds()).toEqual(["model-2", "model-1"]));

    fireEvent.click(openButton);
    fireEvent.click(openButton);
    await waitFor(() => expect(getRowIds()).toEqual(["model-1", "model-2"]));
  });
});

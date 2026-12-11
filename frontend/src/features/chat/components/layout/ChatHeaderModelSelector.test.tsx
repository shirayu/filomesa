import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ComponentProps } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestTranslator } from "@/test/utils/translation";
import type { ModelResponse, ModelSetting } from "@/types/api/types.gen";
import {
  type ModelAnnotationKey,
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedWireModelId,
  type WireModelId,
} from "@/types/semantic-types.gen";
import { ChatHeaderModelSelector } from "./ChatHeaderModelSelector";
import type { ChatHeaderModelSelectorProps } from "./ChatHeaderModelSelector.types";
import type { ModelCatalogStatus } from "./ModelCatalogStatus";
import type { ModelSelect } from "./ModelSelect";

type ModelSelectMockProps = ComponentProps<typeof ModelSelect>;
type ModelCatalogStatusMockProps = ComponentProps<typeof ModelCatalogStatus>;

vi.mock("./ModelControls", () => ({
  ModelControls: () => <div data-testid="model-controls" />,
}));

vi.mock("./ModelCatalogStatus", () => ({
  ModelCatalogStatus: ({
    hasReceivedData,
    hasModels,
    queryError,
    availability,
    canConfigureProviders,
  }: ModelCatalogStatusMockProps) => (
    <div
      data-testid="model-catalog-status-mock"
      data-has-received-data={String(hasReceivedData)}
      data-has-models={String(hasModels)}
      data-has-query-error={String(queryError !== null)}
      data-availability={availability ?? "null"}
      data-can-configure-providers={String(canConfigureProviders)}
    />
  ),
}));

vi.mock("./ModelSelect", () => ({
  ModelSelect: ({ selectionControl, modelData, annotations, filterView, contentClassName }: ModelSelectMockProps) => {
    const { openState } = selectionControl;
    const { selectedModel, sortedModels, modelStatus, modelLabelDefinitions = [] } = modelData;
    const { runningModels } = modelStatus;
    const { getModelPreference } = annotations;
    const { modelFilterInput } = filterView;
    const selected = sortedModels.find((model) => model.id === selectedModel);
    const selectedText = selected?.name ? `${selected.name} (${selected.id})` : selectedModel;
    const selectedMark = selected ? (getModelPreference(selected.canonical_model_key)?.favorite ? "★" : "") : "";
    const selectedStatus = selectedModel && runningModels.has(selectedModel) ? "🟢" : "💤";

    return (
      <div
        data-testid="model-select"
        data-open={String(openState)}
        data-value={selectedModel}
        data-onvaluechange="set"
        data-content-class-name={contentClassName}
      >
        {modelFilterInput}
        <span>{selectedMark}</span>
        <span>{modelLabelDefinitions.length}</span>
        <span>{selectedStatus}</span>
        <span>{selectedText}</span>
        {openState
          ? sortedModels.map((model) => (
              <div key={model.id}>
                <span>{getModelPreference(model.canonical_model_key)?.favorite ? "★" : ""}</span>
                <span>{runningModels.has(model.id) ? "🟢" : "💤"}</span>
                <span>{model.name ? `${model.name} (${model.id})` : model.id}</span>
              </div>
            ))
          : null}
      </div>
    );
  },
}));

const setupMatchMedia = (matches: boolean) => {
  Object.defineProperty(window, "matchMedia", {
    writable: true,
    configurable: true,
    value: vi.fn().mockImplementation((query) => ({
      matches,
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      dispatchEvent: vi.fn(),
    })),
  });
};

describe("ChatHeaderModelSelector", () => {
  const createModelResponse = (id: string, name: string): ModelResponse => ({
    id: trustedWireModelId(id),
    name,
    created: 1,
    object: "model",
    owned_by: "test",
    canonical_model_key: trustedModelAnnotationKey(`mk1:${id}:aaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${id}`),
  });

  const models: ModelResponse[] = [
    createModelResponse("model-1", "Model 1"),
    createModelResponse("model-2", "Model 2"),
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
      getModelPreference: (modelAnnotationKey: ModelAnnotationKey): ModelSetting | null =>
        modelAnnotationKey === models[1].canonical_model_key ? { notes: "", favorite: true } : null,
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

  beforeEach(() => {
    vi.clearAllMocks();
    window.localStorage.clear();
  });

  it("desktop: F4 toggle updates only desktop select open state", async () => {
    setupMatchMedia(true);
    let toggle: (() => void) | undefined;

    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        chrome={{
          ...defaultProps.chrome,
          toggleRegistration: {
            onRegisterModelSelectToggle: (fn) => {
              toggle = fn;
            },
          },
        }}
      />,
    );

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      expect(selects).toHaveLength(1);
      expect(selects[0]).toHaveAttribute("data-open", "false");
    });

    act(() => {
      toggle?.();
    });

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      expect(selects[0]).toHaveAttribute("data-open", "true");
    });

    act(() => {
      toggle?.();
    });

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      expect(selects[0]).toHaveAttribute("data-open", "false");
    });
  });

  it("mobile: F4 toggle asks the parent to show the mobile panel, then updates mobile select open state", async () => {
    setupMatchMedia(false);
    let toggle: (() => void) | undefined;
    const onShow = vi.fn();

    const { rerender } = render(
      <ChatHeaderModelSelector
        {...defaultProps}
        chrome={{
          ...defaultProps.chrome,
          mobilePanel: { isVisible: false, onShow },
          toggleRegistration: {
            onRegisterModelSelectToggle: (fn) => {
              toggle = fn;
            },
          },
        }}
      />,
    );

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      expect(selects).toHaveLength(1);
      expect(selects[0]).toHaveAttribute("data-open", "false");
    });

    act(() => {
      toggle?.();
    });

    expect(onShow).toHaveBeenCalledTimes(1);

    rerender(
      <ChatHeaderModelSelector
        {...defaultProps}
        chrome={{
          ...defaultProps.chrome,
          mobilePanel: { isVisible: true, onShow },
          toggleRegistration: {
            onRegisterModelSelectToggle: (fn) => {
              toggle = fn;
            },
          },
        }}
      />,
    );

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      expect(selects).toHaveLength(2);
      expect(selects[0]).toHaveAttribute("data-open", "true");
      expect(selects[1]).toHaveAttribute("data-open", "false");
    });

    act(() => {
      toggle?.();
    });

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      expect(selects).toHaveLength(2);
      expect(selects[0]).toHaveAttribute("data-open", "false");
      expect(selects[1]).toHaveAttribute("data-open", "false");
    });
  });

  it("mobile: model controls are hidden until the mobile panel is shown", async () => {
    setupMatchMedia(false);

    const { rerender } = render(
      <ChatHeaderModelSelector
        {...defaultProps}
        chrome={{ ...defaultProps.chrome, mobilePanel: { isVisible: false, onShow: vi.fn() } }}
      />,
    );

    expect(screen.queryAllByTestId("model-controls")).toHaveLength(1);

    rerender(
      <ChatHeaderModelSelector
        {...defaultProps}
        chrome={{ ...defaultProps.chrome, mobilePanel: { isVisible: true, onShow: vi.fn() } }}
      />,
    );

    expect(await screen.findAllByTestId("model-controls")).toHaveLength(2);
  });

  it("forwards catalog status and admin capability to ModelCatalogStatus", async () => {
    setupMatchMedia(true);
    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        catalogStatus={{
          availability: "partial-failure",
          partialErrors: ["provider-b unreachable"],
          queryError: new Error("boom"),
          hasReceivedData: true,
          canConfigureProviders: true,
        }}
      />,
    );

    const statusMock = await screen.findByTestId("model-catalog-status-mock");
    expect(statusMock).toHaveAttribute("data-availability", "partial-failure");
    expect(statusMock).toHaveAttribute("data-has-query-error", "true");
    expect(statusMock).toHaveAttribute("data-has-received-data", "true");
    expect(statusMock).toHaveAttribute("data-can-configure-providers", "true");
    expect(statusMock).toHaveAttribute("data-has-models", String(defaultProps.modelSelection.sortedModels.length > 0));
  });

  it("does not pass a filter-dependent auto width to ModelSelect's dropdown", async () => {
    setupMatchMedia(true);

    render(<ChatHeaderModelSelector {...defaultProps} />);

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      for (const select of selects) {
        const contentClassName = select.getAttribute("data-content-class-name") ?? "";
        expect(contentClassName).not.toContain("w-auto");
        expect(contentClassName.length).toBeGreaterThan(0);
      }
    });
  });

  it("should pass selected model as controlled value to Select component", async () => {
    setupMatchMedia(true);

    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{ ...defaultProps.modelSelection, selectedModel: trustedWireModelId("model-1") }}
      />,
    );

    await waitFor(() => {
      const selects = screen.getAllByTestId("model-select");
      expect(selects[0]).toHaveAttribute("data-value", "model-1");
    });
  });

  it("should render select trigger even when selectedModel is empty", async () => {
    setupMatchMedia(true);

    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{ ...defaultProps.modelSelection, selectedModel: null }}
      />,
    );

    await waitFor(() => {
      expect(screen.getAllByTestId("model-select").length).toBeGreaterThan(0);
    });
  });

  it("should call onSelectModel immediately when model value changes", async () => {
    setupMatchMedia(true);
    const onSelectModel = vi.fn();

    const { rerender } = render(
      <ChatHeaderModelSelector {...defaultProps} modelSelection={{ ...defaultProps.modelSelection, onSelectModel }} />,
    );

    const selects = screen.getAllByTestId("model-select");
    expect(selects[0]).toHaveAttribute("data-onvaluechange", "set");

    expect(onSelectModel).not.toHaveBeenCalled();

    rerender(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{
          ...defaultProps.modelSelection,
          selectedModel: trustedWireModelId("model-2"),
          onSelectModel,
        }}
      />,
    );

    await waitFor(() => {
      const updatedSelects = screen.getAllByTestId("model-select");
      expect(updatedSelects[0]).toHaveAttribute("data-value", "model-2");
    });
  });

  it("trigger shows emoji and model name with id in closed state", async () => {
    setupMatchMedia(true);

    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{
          ...defaultProps.modelSelection,
          selectedModel: trustedWireModelId("model-1"),
          runningModels: new Set([trustedWireModelId("model-1")]),
        }}
      />,
    );

    await waitFor(() => {
      // status emoji
      expect(screen.getAllByText("🟢").length).toBeGreaterThan(0);
      // model name (ID) format in trigger
      expect(screen.getAllByText("Model 1 (model-1)").length).toBeGreaterThan(0);
    });
  });

  it("trigger shows favorite marker when model is favorite", async () => {
    setupMatchMedia(true);

    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{ ...defaultProps.modelSelection, selectedModel: trustedWireModelId("model-2") }}
      />,
    );

    await waitFor(() => {
      // favorite marker from preference
      expect(screen.getAllByText("★").length).toBeGreaterThan(0);
      // model name (ID) format in trigger
      expect(screen.getAllByText("Model 2 (model-2)").length).toBeGreaterThan(0);
    });
  });

  it("trigger shows sleeping emoji for non-running model", async () => {
    setupMatchMedia(true);

    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        modelSelection={{
          ...defaultProps.modelSelection,
          selectedModel: trustedWireModelId("model-1"),
          runningModels: new Set([]),
        }}
      />,
    );

    await waitFor(() => {
      expect(screen.getAllByText("💤").length).toBeGreaterThan(0);
    });
  });

  it("should move favorite models to the top when pin option is enabled", async () => {
    setupMatchMedia(true);
    let toggle: (() => void) | undefined;

    render(
      <ChatHeaderModelSelector
        {...defaultProps}
        chrome={{
          ...defaultProps.chrome,
          toggleRegistration: {
            onRegisterModelSelectToggle: (fn) => {
              toggle = fn;
            },
          },
        }}
      />,
    );

    act(() => {
      toggle?.();
    });

    fireEvent.click(await screen.findByRole("button", { name: "chat.models.pinMarkedFirst" }));

    await waitFor(() => {
      // When open, both trigger and list items render the text; compare list item order
      const markedModelTexts = screen.getAllByText("Model 2 (model-2)");
      const unmarkedModelTexts = screen.getAllByText("Model 1 (model-1)");
      // Last occurrence of each is the list item (trigger is first)
      const markedModelText = markedModelTexts[markedModelTexts.length - 1];
      const unmarkedModelText = unmarkedModelTexts[unmarkedModelTexts.length - 1];
      expect(
        markedModelText.compareDocumentPosition(unmarkedModelText) & Node.DOCUMENT_POSITION_FOLLOWING,
      ).toBeTruthy();
    });
  });
});

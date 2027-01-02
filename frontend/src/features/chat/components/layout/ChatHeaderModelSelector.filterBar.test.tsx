import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ModelLibraryLinkProvider } from "@/components/model-selector";
import { MODEL_SELECTOR_GROUP_LONG_PRESS_DURATION_MS } from "@/constants/ui";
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
import type { ModelSelect } from "./ModelSelect";

type ModelSelectMockProps = ComponentProps<typeof ModelSelect>;

vi.mock("./ModelControls", () => ({
  ModelControls: () => <div data-testid="model-controls" />,
}));

vi.mock("./ModelSelect", () => ({
  ModelSelect: ({ selectionControl, modelData, annotations, filterView }: ModelSelectMockProps) => {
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
      <div data-testid="model-select" data-open={String(openState)} data-value={selectedModel} data-onvaluechange="set">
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

describe("ChatHeaderModelSelector filter bar controls", () => {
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

  afterEach(() => {
    vi.useRealTimers();
  });

  it("puts the filter input in a full-width row before wrapping mobile controls", () => {
    setupMatchMedia(true);

    render(<ChatHeaderModelSelector {...defaultProps} />);

    const controls = screen.getByTestId("model-select-filter-controls");
    const filterBar = controls.parentElement;
    if (!filterBar) throw new Error("Expected filter controls to be inside the filter bar");
    expect(filterBar).toHaveClass("flex-col", "md:flex-row");
    expect(controls).toHaveClass("flex-wrap");
    expect(screen.getByText("chat.models.groupingByHeading").parentElement).toHaveClass("hidden", "md:flex");
  });

  it("places the model library link between the filter input and favorite control", () => {
    setupMatchMedia(true);

    render(
      <ModelLibraryLinkProvider value={(_, label) => <a href="/models">{label}</a>}>
        <ChatHeaderModelSelector {...defaultProps} />
      </ModelLibraryLinkProvider>,
    );

    const filterControls = screen.getByTestId("model-select-filter-controls");
    const librarySlot = screen.getByTestId("model-select-library-link-slot");
    const favoriteControl = screen.getByRole("button", { name: "chat.models.pinMarkedFirst" });
    const filterInput = screen.getByPlaceholderText("chat.models.filterPlaceholder");

    expect(screen.getByRole("link", { name: "navigation.models" })).toHaveAttribute("href", "/models");
    expect(filterInput.compareDocumentPosition(librarySlot) & Node.DOCUMENT_POSITION_FOLLOWING).not.toBe(0);
    expect(librarySlot.compareDocumentPosition(favoriteControl) & Node.DOCUMENT_POSITION_FOLLOWING).not.toBe(0);
    expect(librarySlot.parentElement).toBe(filterControls);
  });

  it("clears the model filter from the filter bar", async () => {
    const user = userEvent.setup();
    setupMatchMedia(true);

    render(<ChatHeaderModelSelector {...defaultProps} />);

    const input = await screen.findByPlaceholderText("chat.models.filterPlaceholder");
    await user.type(input, "missing");
    await user.click(screen.getByRole("button", { name: "Clear search" }));

    expect(input).toHaveValue("");
  });

  describe("Group button", () => {
    it("renders the group button", async () => {
      setupMatchMedia(true);

      render(<ChatHeaderModelSelector {...defaultProps} />);

      await waitFor(() => {
        expect(screen.getByRole("button", { name: "chat.models.grouping" })).toBeInTheDocument();
      });
    });

    it("cycles grouping mode on click: none -> provider -> family -> none", async () => {
      setupMatchMedia(true);

      render(<ChatHeaderModelSelector {...defaultProps} />);

      const getGroupBtn = () => screen.getByRole("button", { name: "chat.models.grouping" });
      await waitFor(() => {
        expect(getGroupBtn()).toBeInTheDocument();
      });

      // none -> provider
      act(() => {
        fireEvent.click(getGroupBtn());
      });
      await waitFor(() => {
        expect(screen.getByText("P")).toBeInTheDocument();
      });

      // provider -> family
      act(() => {
        fireEvent.click(getGroupBtn());
      });
      await waitFor(() => {
        expect(screen.getByText("F")).toBeInTheDocument();
      });

      // family -> none
      act(() => {
        fireEvent.click(getGroupBtn());
      });
      await waitFor(() => {
        expect(screen.queryByText("F")).not.toBeInTheDocument();
        expect(screen.queryByText("P")).not.toBeInTheDocument();
      });

      // none -> provider
      act(() => {
        fireEvent.click(getGroupBtn());
      });
      await waitFor(() => {
        expect(screen.getByText("P")).toBeInTheDocument();
      });
    });

    it("long press resets grouping mode to none", () => {
      setupMatchMedia(true);
      vi.useFakeTimers();

      render(<ChatHeaderModelSelector {...defaultProps} />);

      const groupButton = screen.getByRole("button", { name: "chat.models.grouping" });

      fireEvent.click(groupButton);
      expect(screen.getByText("P")).toBeInTheDocument();

      fireEvent.pointerDown(groupButton);
      act(() => vi.advanceTimersByTime(MODEL_SELECTOR_GROUP_LONG_PRESS_DURATION_MS - 1));
      expect(screen.getByText("P")).toBeInTheDocument();

      act(() => vi.advanceTimersByTime(1));
      expect(screen.queryByText("P")).not.toBeInTheDocument();
      fireEvent.pointerUp(groupButton);
    });

    it("group button is highlighted when grouping is active (provider)", async () => {
      setupMatchMedia(true);
      render(<ChatHeaderModelSelector {...defaultProps} />);

      const groupBtn = await screen.findByRole("button", { name: "chat.models.grouping" });
      fireEvent.click(groupBtn);

      await waitFor(() => {
        expect(groupBtn.className).toContain("bg-info");
      });
    });

    it("group button is highlighted when grouping is active (family)", async () => {
      setupMatchMedia(true);
      render(<ChatHeaderModelSelector {...defaultProps} />);

      const groupBtn = await screen.findByRole("button", { name: "chat.models.grouping" });
      fireEvent.click(groupBtn);
      fireEvent.click(groupBtn);

      await waitFor(() => {
        expect(groupBtn.className).toContain("bg-info");
      });
    });

    it("group button is not highlighted when groupingMode is none", async () => {
      setupMatchMedia(true);
      render(<ChatHeaderModelSelector {...defaultProps} />);

      await waitFor(() => {
        const groupBtn = screen.getByRole("button", { name: "chat.models.grouping" });
        expect(groupBtn.className).not.toContain("bg-info");
      });
    });
  });

  describe("Collapse all button", () => {
    it("renders the collapse all button", async () => {
      setupMatchMedia(true);

      render(<ChatHeaderModelSelector {...defaultProps} />);

      await waitFor(() => {
        const btn = screen.getByRole("button", { name: /chat\.models\.(collapseAll|expandAll)/ });
        expect(btn).toBeInTheDocument();
      });
    });

    it("collapse all button is disabled when grouping mode is none", async () => {
      setupMatchMedia(true);
      render(<ChatHeaderModelSelector {...defaultProps} />);

      await waitFor(() => {
        const btn = screen.getByRole("button", { name: /chat\.models\.(collapseAll|expandAll)/ });
        expect(btn).toBeDisabled();
      });
    });

    it("collapse all button is enabled when grouping mode is provider", async () => {
      setupMatchMedia(true);
      render(<ChatHeaderModelSelector {...defaultProps} />);

      fireEvent.click(await screen.findByRole("button", { name: "chat.models.grouping" }));

      await waitFor(() => {
        const btn = screen.getByRole("button", { name: /chat\.models\.(collapseAll|expandAll)/ });
        expect(btn).not.toBeDisabled();
      });
    });
  });

  describe("Filter popover", () => {
    it("renders the filter button", async () => {
      setupMatchMedia(true);

      render(<ChatHeaderModelSelector {...defaultProps} />);

      await waitFor(() => {
        expect(screen.getByRole("button", { name: "chat.models.filterOptions" })).toBeInTheDocument();
      });
    });

    it("filter button is highlighted when running-only filter is active", async () => {
      setupMatchMedia(true);
      render(<ChatHeaderModelSelector {...defaultProps} />);

      fireEvent.click(await screen.findByRole("button", { name: "chat.models.filterOptions" }));
      fireEvent.click(await screen.findByRole("radio", { name: "chat.models.runningRunning" }));

      await waitFor(() => {
        const filterBtn = screen.getByRole("button", { name: "chat.models.filterOptions" });
        expect(filterBtn.className).toContain("bg-info");
      });
    });

    it("filter button is not highlighted when no filter is active", async () => {
      setupMatchMedia(true);
      render(<ChatHeaderModelSelector {...defaultProps} />);

      await waitFor(() => {
        const filterBtn = screen.getByRole("button", { name: "chat.models.filterOptions" });
        expect(filterBtn.className).not.toContain("bg-info");
      });
    });
  });
});

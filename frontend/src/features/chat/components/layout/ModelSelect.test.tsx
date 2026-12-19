import { fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ModelResponse, ModelSetting, ModelSettingUpdate } from "@/types/api/types.gen";
import {
  type ModelAnnotationKey,
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedWireModelId,
  type WireModelId,
} from "@/types/semantic-types.gen";
import {
  ModelSelect,
  type ModelSelectAnnotationsProps,
  type ModelSelectDataProps,
  type ModelSelectFilterViewProps,
  type ModelSelectGroupingViewProps,
  type ModelSelectSelectionControlProps,
} from "./ModelSelect";

vi.mock("@/components/ui/popover", async () => (await import("./ModelSelect.testUtils")).popoverMocks);
vi.mock(
  "@/components/ModelAnnotationPopover",
  async () => (await import("./ModelSelect.testUtils")).modelAnnotationPopoverMocks,
);
vi.mock("virtua", async () => (await import("./ModelSelect.testUtils")).virtualListMocks);
vi.mock("./ModelSelectItem", async () => (await import("./ModelSelect.testUtils")).modelSelectItemMocks);

const baseModelData: ModelSelectDataProps = {
  selectedModel: null,
  sortedModels: [],
  visibleModels: [],
  modelStatus: { runningModels: new Set<WireModelId>(), lockedModels: new Set<WireModelId>() },
  isLoadingModels: false,
};

const baseFilterView: ModelSelectFilterViewProps = {
  modelFilter: "",
  modelFilterInput: null,
  hasVisibleMatches: true,
};

const baseGroupingView: ModelSelectGroupingViewProps = {};

const baseSelectionControl: ModelSelectSelectionControlProps = {
  selectTriggerRef: { current: null },
  openState: false,
  handleModelValueChange: vi.fn(),
  handleSelectOpenChange: vi.fn(),
};

const baseAnnotations: ModelSelectAnnotationsProps = {
  getModelPreference: (_: ModelAnnotationKey): ModelSetting | null => null,
};

const baseProps = {
  modelData: baseModelData,
  filterView: baseFilterView,
  groupingView: baseGroupingView,
  selectionControl: baseSelectionControl,
  annotations: baseAnnotations,
  contentClassName: "",
  t: (key: string) => key,
};

const modelStem = (id: string): string =>
  id
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^-+/, "model-");

const createModelResponse = (
  id: string,
  name: string | null = null,
  overrides: Partial<ModelResponse> = {},
): ModelResponse => {
  const stem = modelStem(id);
  return {
    id: trustedWireModelId(id),
    name,
    created: 0,
    object: "model",
    owned_by: "",
    canonical_model_key: trustedModelAnnotationKey(`mk1:${stem}:aaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${stem}`),
    ...overrides,
  };
};

const model: ModelResponse = createModelResponse("gpt-4", "GPT-4");

describe("ModelSelect", () => {
  it("renders SelectTrigger while loading (no models yet)", () => {
    render(<ModelSelect {...baseProps} modelData={{ ...baseModelData, isLoadingModels: true }} />);
    expect(screen.getByTestId("model-select-trigger")).toBeInTheDocument();
  });

  it("renders SelectTrigger when no model is selected", () => {
    render(<ModelSelect {...baseProps} />);
    expect(screen.getByTestId("model-select-trigger")).toBeInTheDocument();
  });

  it("disables trigger when loading", () => {
    render(<ModelSelect {...baseProps} modelData={{ ...baseModelData, isLoadingModels: true }} />);
    expect(screen.getByTestId("model-select-trigger")).toBeDisabled();
  });

  it("disables trigger when no models available", () => {
    render(<ModelSelect {...baseProps} modelData={{ ...baseModelData, selectedModel: null, sortedModels: [] }} />);
    expect(screen.getByTestId("model-select-trigger")).toBeDisabled();
  });

  it("shows why the model list is empty when empty selection is allowed", () => {
    render(
      <ModelSelect
        {...baseProps}
        filterView={{ ...baseFilterView, hasVisibleMatches: false }}
        selectionControl={{ ...baseSelectionControl, allowEmptySelection: true, openState: true }}
      />,
    );

    expect(screen.getByTestId("model-select-trigger")).not.toBeDisabled();
    expect(screen.getByText("chat.models.emptyCatalog")).toBeInTheDocument();
    expect(screen.queryByText("chat.models.configureProviderHint")).not.toBeInTheDocument();
  });

  it("shows the placeholder instead of the literal string null when no model is selected", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{ ...baseModelData, selectedModel: null, sortedModels: [model], visibleModels: [model] }}
        selectionControl={{ ...baseSelectionControl, allowEmptySelection: true }}
      />,
    );
    const valueSpan = screen.getByTestId("model-select-value");
    expect(valueSpan).toHaveTextContent("chat.models.select");
    expect(valueSpan).not.toHaveTextContent("null");
  });

  it("hides the filter header for a genuinely empty catalog", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{ ...baseModelData, sortedModels: [], visibleModels: [] }}
        filterView={{ ...baseFilterView, hasVisibleMatches: false }}
        selectionControl={{ ...baseSelectionControl, allowEmptySelection: true, openState: true }}
      />,
    );
    expect(screen.queryByTestId("model-select-filter-input")).not.toBeInTheDocument();
  });

  it("keeps the filter header visible when models exist but the filtered result is empty", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{ ...baseModelData, sortedModels: [model], visibleModels: [] }}
        filterView={{
          ...baseFilterView,
          modelFilter: "nomatch",
          modelFilterInput: <input />,
          hasVisibleMatches: false,
        }}
        selectionControl={{ ...baseSelectionControl, allowEmptySelection: true, openState: true }}
      />,
    );
    expect(screen.getByTestId("model-select-filter-input")).toBeInTheDocument();
    expect(screen.getByText("chat.models.filterEmpty")).toBeInTheDocument();
  });

  it("keeps the filter header visible when a facet filter empties the displayed set but the raw catalog has models", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{ ...baseModelData, sortedModels: [], visibleModels: [], hasCatalogModels: true }}
        filterView={{ ...baseFilterView, hasVisibleMatches: false }}
        selectionControl={{ ...baseSelectionControl, allowEmptySelection: true, openState: true }}
      />,
    );
    expect(screen.getByTestId("model-select-filter-input")).toBeInTheDocument();
  });

  it("allows empty selection when enabled", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{ ...baseModelData, selectedModel: null, sortedModels: [model], visibleModels: [model] }}
        selectionControl={{ ...baseSelectionControl, allowEmptySelection: true }}
      />,
    );
    expect(screen.getByTestId("model-select-trigger")).not.toBeDisabled();
  });

  it("enables trigger when model is selected and models are loaded", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model],
          visibleModels: [model],
        }}
      />,
    );
    expect(screen.getByTestId("model-select-trigger")).not.toBeDisabled();
  });

  it("shows selected model display name in trigger", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model],
          visibleModels: [model],
        }}
      />,
    );
    expect(screen.getByText(/GPT-4/)).toBeInTheDocument();
  });

  it("hides runtime status for an unmanaged model", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model],
          visibleModels: [model],
        }}
      />,
    );
    expect(screen.queryByText("💤")).not.toBeInTheDocument();
  });

  it("shows runtime status for a manageable model", () => {
    const manageableModel = { ...model, supports_model_management: true };
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [manageableModel],
          visibleModels: [manageableModel],
        }}
      />,
    );
    expect(screen.getByText("💤")).toBeInTheDocument();
  });

  it("truncates long selected model names in trigger", () => {
    const longNameModel = createModelResponse(
      "provider/some-extremely-long-model-id-with-many-segments",
      "A very long model name that should not overflow the select trigger",
    );

    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: longNameModel.id,
          sortedModels: [longNameModel],
          visibleModels: [longNameModel],
        }}
      />,
    );

    const text = screen.getByText(
      "A very long model name that should not overflow the select trigger (provider/some-extremely-long-model-id-with-many-segments)",
    );
    const row = text.closest("div");

    expect(row).not.toBeNull();
    expect(row).toHaveClass("w-0");
    expect(row).toHaveClass("overflow-hidden");
    expect(row).toHaveClass("whitespace-nowrap");
    expect(text).toHaveClass("block");
    expect(text).toHaveClass("w-0");
    expect(text).toHaveClass("overflow-hidden");
    expect(text).toHaveClass("text-ellipsis");
    expect(text).toHaveClass("whitespace-nowrap");
  });

  it("renders a scrollable model list when open", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model],
          visibleModels: [model],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );

    expect(screen.getByTestId("popover-content")).toBeInTheDocument();
    const scrollContainer = screen.getByText("gpt-4").closest(".model-select-scrollbar");
    expect(scrollContainer).not.toBeNull();
    expect(scrollContainer).toHaveClass("overflow-y-auto");
  });

  it("adds subtle separators between model rows", () => {
    const secondModel = createModelResponse("gpt-3", "GPT-3");

    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model, secondModel],
          visibleModels: [model, secondModel],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );

    const rows = screen.getAllByTestId("model-select-virtual-row");
    expect(rows[0]).toHaveClass("min-w-0");
    expect(rows[0]).toHaveClass("border-b-2");
    expect(rows[0]).toHaveClass("border-border/60");
    expect(rows[1]).toHaveClass("min-w-0");
    expect(rows[1]).toHaveClass("border-b-2");
    expect(rows[1]).toHaveClass("border-border/60");
  });

  it("renders annotation controls without selecting the model", () => {
    const handleModelValueChange = vi.fn();
    const onSaveModelAnnotation = vi.fn();

    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model],
          visibleModels: [model],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true, handleModelValueChange }}
        annotations={{ ...baseAnnotations, onSaveModelAnnotation }}
      />,
    );

    const annotationButton = screen.getByRole("button", { name: "models.annotation.button" });
    expect(annotationButton).toHaveAttribute("title", "models.annotation.button");
    expect(annotationButton).not.toHaveClass("border");
    fireEvent.click(annotationButton);

    expect(handleModelValueChange).not.toHaveBeenCalled();
  });

  it("keeps the model selector open while saving the favorite without selecting the model", () => {
    const handleModelValueChange = vi.fn();
    const handleSelectOpenChange = vi.fn();
    const onSaveModelAnnotation = vi.fn();
    const preference = { alias: "Daily", notes: "fast", label_ids: [], favorite: false };

    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model],
          visibleModels: [model],
        }}
        selectionControl={{
          ...baseSelectionControl,
          openState: true,
          handleModelValueChange,
          handleSelectOpenChange,
        }}
        annotations={{
          ...baseAnnotations,
          getModelPreference: () => preference,
          onSaveModelAnnotation,
        }}
      />,
    );

    const rowFavorite = within(screen.getByTestId("model-select-favorite-slot")).getByRole("button", {
      name: "chat.models.favoriteAdd",
    });
    fireEvent.click(rowFavorite);

    expect(onSaveModelAnnotation).toHaveBeenCalledWith(model.canonical_model_key, { favorite: true });
    expect(handleModelValueChange).not.toHaveBeenCalled();
    expect(handleSelectOpenChange).not.toHaveBeenCalled();
    expect(screen.getByTestId("popover-content")).toBeInTheDocument();
  });

  it.each([
    { favorite: false, label: "chat.models.favoriteAdd", expected: true },
    { favorite: true, label: "chat.models.favoriteRemove", expected: false },
  ])(
    "toggles the selected model favorite from the closed trigger when favorite=$favorite",
    ({ favorite, label, expected }) => {
      const onSaveModelAnnotation = vi.fn();
      const handleSelectOpenChange = vi.fn();

      render(
        <ModelSelect
          {...baseProps}
          modelData={{
            ...baseModelData,
            selectedModel: trustedWireModelId("gpt-4"),
            sortedModels: [model],
            visibleModels: [model],
          }}
          selectionControl={{ ...baseSelectionControl, handleSelectOpenChange }}
          annotations={{
            ...baseAnnotations,
            getModelPreference: () => ({ alias: "", notes: "", label_ids: [], favorite }),
            onSaveModelAnnotation,
          }}
        />,
      );

      const slot = screen.getByTestId("model-select-trigger-favorite-slot");
      fireEvent.click(within(slot).getByRole("button", { name: label }));

      expect(onSaveModelAnnotation).toHaveBeenCalledWith(model.canonical_model_key, { favorite: expected });
      expect(handleSelectOpenChange).not.toHaveBeenCalled();
    },
  );

  it("hides the trigger favorite button when no model is selected", () => {
    render(<ModelSelect {...baseProps} />);

    expect(screen.queryByTestId("model-select-trigger-favorite-slot")).not.toBeInTheDocument();
  });

  it("keeps favorite-pinned rows visible until the selector closes", () => {
    const secondModel = createModelResponse("gpt-3", "GPT-3");
    const thirdModel = createModelResponse("gpt-2", "GPT-2");
    let secondModelIsFavorite = true;
    const getModelPreference = (key: ModelAnnotationKey): ModelSetting | null => {
      if (key === secondModel.canonical_model_key && secondModelIsFavorite) return { favorite: true };
      return null;
    };
    const onSaveModelAnnotation = vi.fn((_key: ModelAnnotationKey, preference: ModelSettingUpdate) => {
      secondModelIsFavorite = preference.favorite === true;
    });
    const props = {
      ...baseProps,
      modelData: {
        ...baseModelData,
        sortedModels: [model, secondModel, thirdModel],
        visibleModels: [model, secondModel, thirdModel],
      },
      groupingView: {
        modelGroups: [{ key: "provider", label: "Provider", models: [model, secondModel, thirdModel] }],
        groupingMode: "provider" as const,
        collapsedGroups: new Set(["provider"]),
        isPinMarkedModelsFirst: true,
      },
      selectionControl: { ...baseSelectionControl, openState: true },
      annotations: { getModelPreference, onSaveModelAnnotation },
    };
    const { rerender } = render(<ModelSelect {...props} />);
    const getRowOrder = () =>
      screen.getAllByTestId("model-select-virtual-row").map((row) => row.getAttribute("data-model-select-row-key"));
    const initialOrder = getRowOrder();
    const secondModelRow = screen
      .getAllByTestId("model-select-virtual-row")
      .find((row) => row.textContent?.includes(secondModel.id));
    const favoriteButton = secondModelRow?.querySelector<HTMLButtonElement>(
      '[data-testid="model-select-favorite-slot"] button',
    );

    expect(initialOrder).toContain(`model:${secondModel.id}`);
    if (!favoriteButton) throw new Error("Expected a favorite button in the pinned model row");
    fireEvent.click(favoriteButton);
    rerender(<ModelSelect {...props} annotations={{ ...props.annotations }} />);

    expect(getRowOrder()).toEqual(initialOrder);
    expect(screen.getByText(secondModel.id)).toBeInTheDocument();
    expect(screen.getByTestId("popover-content")).toBeInTheDocument();
  });
});

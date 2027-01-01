import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { ModelResponse, ModelSetting } from "@/types/api/types.gen";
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
vi.mock("react-router", () => ({
  Link: ({ to, ...props }: { to: string } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => <a href={to} {...props} />,
}));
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

describe("ModelSelect presentation", () => {
  it("links to the model library and closes the dropdown on navigation", () => {
    const handleSelectOpenChange = vi.fn();
    render(
      <ModelSelect
        {...baseProps}
        selectionControl={{ ...baseSelectionControl, openState: true, handleSelectOpenChange }}
      />,
    );

    const modelsLink = screen.getByRole("link", { name: "navigation.models" });
    expect(modelsLink).toHaveAttribute("href", "/models");
    modelsLink.click();
    expect(handleSelectOpenChange).toHaveBeenCalledWith(false);
  });

  it("keeps the dropdown width fixed regardless of the filtered result set", () => {
    const wideModel = createModelResponse(
      "provider/some-extremely-long-model-id-with-many-segments",
      "A very long model name that would otherwise stretch the dropdown",
    );

    const { rerender } = render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model, wideModel],
          visibleModels: [model, wideModel],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );

    const widthBeforeFilter = screen.getByTestId("popover-content").style.width;
    expect(widthBeforeFilter).toMatch(/ch$/);

    // Narrowing the visible/filtered models (but not the underlying sortedModels catalog)
    // must not change the dropdown's computed width.
    rerender(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [model, wideModel],
          visibleModels: [model],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );

    const widthAfterFilter = screen.getByTestId("popover-content").style.width;
    expect(widthAfterFilter).toBe(widthBeforeFilter);
  });

  it("sizes the dropdown width from the longest model label in the full (unfiltered) catalog", () => {
    const shortModel = createModelResponse("gpt-4", "GPT-4");
    const wideModel = createModelResponse(
      "provider/some-extremely-long-model-id-with-many-segments",
      "A very long model name that would otherwise stretch the dropdown",
    );

    const { rerender } = render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [shortModel],
          visibleModels: [shortModel],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );
    const narrowWidth = Number.parseFloat(screen.getByTestId("popover-content").style.width);

    rerender(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gpt-4"),
          sortedModels: [shortModel, wideModel],
          visibleModels: [shortModel, wideModel],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );
    const wideWidth = Number.parseFloat(screen.getByTestId("popover-content").style.width);

    expect(wideWidth).toBeGreaterThan(narrowWidth);
  });

  it("renders supported directional capability badges", () => {
    const visionModel = createModelResponse("qwen3-vl-32b/instruct:Q4_K_M", null, {
      capabilities: { image_input: "supported", image_output: "unsupported" },
    });

    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: visionModel.id,
          sortedModels: [visionModel],
          visibleModels: [visionModel],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );

    expect(screen.getByText("chat.models.capability.image_input")).toBeInTheDocument();
    expect(screen.queryByText("chat.models.capability.image_output")).not.toBeInTheDocument();
  });

  it("does not render badges for unknown or unsupported capabilities", () => {
    const plainModel = createModelResponse("qwen3-30b/instruct:Q4_K_M", null, {
      capabilities: { image_input: "unknown", image_output: "unsupported" },
    });

    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: plainModel.id,
          sortedModels: [plainModel],
          visibleModels: [plainModel],
        }}
        selectionControl={{ ...baseSelectionControl, openState: true }}
      />,
    );

    expect(screen.queryByText("chat.models.capability.image_input")).not.toBeInTheDocument();
  });
});

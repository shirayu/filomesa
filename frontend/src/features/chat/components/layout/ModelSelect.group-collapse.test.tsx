import { fireEvent, render, screen } from "@testing-library/react";
import type * as React from "react";
import { describe, expect, it, vi } from "vitest";
import type { ModelResponse, ModelSetting } from "@/types/api/types.gen";
import {
  type ModelAnnotationKey,
  trustedModelAnnotationKey,
  trustedModelMatchKey,
  trustedWireModelId,
  type WireModelId,
} from "@/types/semantic-types.gen";
import type { ModelGroup } from "@/utils/modelGrouping";
import {
  ModelSelect,
  type ModelSelectAnnotationsProps,
  type ModelSelectDataProps,
  type ModelSelectFilterViewProps,
  type ModelSelectGroupingViewProps,
  type ModelSelectSelectionControlProps,
} from "./ModelSelect";

vi.mock("react-router", () => ({
  Link: ({ to, ...props }: { to: string } & React.AnchorHTMLAttributes<HTMLAnchorElement>) => <a href={to} {...props} />,
}));

vi.mock("@/components/ui/popover", () => ({
  Popover: ({ children }: { children: React.ReactNode }) => <div data-testid="popover-root">{children}</div>,
  PopoverTrigger: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  PopoverContent: ({ children }: { children: React.ReactNode }) => <div data-testid="popover-content">{children}</div>,
}));

vi.mock("@/components/ModelAnnotationPopover", () => ({
  ModelAnnotationPopover: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

type MockVListProps = {
  children?: React.ReactNode | ((item: unknown, index: number) => React.ReactNode);
  data?: readonly unknown[];
  className?: string;
  "data-testid"?: string;
  onKeyDown?: React.KeyboardEventHandler<HTMLDivElement>;
};

vi.mock("virtua", () => ({
  VList: ({ children, data, ...props }: MockVListProps) => {
    const renderedChildren = typeof children === "function" ? data?.map(children) : children;
    return <div {...props}>{renderedChildren}</div>;
  },
}));

vi.mock("./ModelSelectItem", () => ({
  ModelSelectItem: ({
    modelInfo,
    annotationControl,
  }: {
    modelInfo: { model: ModelResponse };
    annotationControl?: React.ReactNode;
  }) => (
    <div>
      <button type="button">{modelInfo.model.id}</button>
      {annotationControl}
    </div>
  ),
}));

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
  openState: true,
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

const createModelResponse = (id: string, name: string | null = null): ModelResponse => {
  const stem = modelStem(id);
  return {
    id: trustedWireModelId(id),
    name,
    created: 0,
    object: "model",
    owned_by: "",
    canonical_model_key: trustedModelAnnotationKey(`mk1:${stem}:aaaaaaaa`),
    model_match_key: trustedModelMatchKey(`mm1:${stem}`),
  };
};

describe("ModelSelect group collapse", () => {
  const modelA = createModelResponse("gemma-4-12b:Q4", "Gemma 4 12B");
  const modelB = createModelResponse("qwen3-30b:Q4", "Qwen3 30B");
  const groups: ModelGroup[] = [
    { key: "gemma", label: "Gemma", models: [modelA] },
    { key: "qwen", label: "Qwen", models: [modelB] },
  ];

  it("hides model items when group is collapsed", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gemma-4-12b:Q4"),
          sortedModels: [modelA, modelB],
          visibleModels: [modelA, modelB],
        }}
        groupingView={{
          ...baseGroupingView,
          modelGroups: groups,
          groupingMode: "provider",
          collapsedGroups: new Set(["qwen"]),
          onToggleGroup: vi.fn(),
        }}
      />,
    );

    expect(screen.queryByText("qwen3-30b:Q4")).not.toBeInTheDocument();
  });

  it("calls onToggleGroup with group key when header is clicked", () => {
    const onToggleGroup = vi.fn();
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gemma-4-12b:Q4"),
          sortedModels: [modelA, modelB],
          visibleModels: [modelA, modelB],
        }}
        groupingView={{
          ...baseGroupingView,
          modelGroups: groups,
          groupingMode: "provider",
          collapsedGroups: new Set(),
          onToggleGroup,
        }}
      />,
    );

    const headers = document.querySelectorAll(".sticky.top-0");
    fireEvent.click(headers[1]);
    expect(onToggleGroup).toHaveBeenCalledWith("qwen");
  });

  it("shows pinned models outside collapsed container when isPinMarkedModelsFirst=true", () => {
    const pinnedModel = createModelResponse("qwen3-30b:Q4", "Qwen3 30B");
    const unpinnedModel = createModelResponse("qwen3-7b:Q4", "Qwen3 7B");
    const groupsWithPin: ModelGroup[] = [
      { key: "gemma", label: "Gemma", models: [modelA] },
      { key: "qwen", label: "Qwen", models: [pinnedModel, unpinnedModel] },
    ];
    const getModelPreference = (key: ModelAnnotationKey): ModelSetting | null =>
      key === pinnedModel.canonical_model_key ? { favorite: true, notes: "" } : null;

    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gemma-4-12b:Q4"),
          sortedModels: [modelA, pinnedModel, unpinnedModel],
          visibleModels: [modelA, pinnedModel, unpinnedModel],
        }}
        groupingView={{
          ...baseGroupingView,
          modelGroups: groupsWithPin,
          groupingMode: "provider",
          collapsedGroups: new Set(["qwen"]),
          onToggleGroup: vi.fn(),
          isPinMarkedModelsFirst: true,
        }}
        annotations={{ ...baseAnnotations, getModelPreference }}
      />,
    );

    expect(screen.getAllByText("qwen3-30b:Q4")).toHaveLength(1);
    expect(screen.queryByText("qwen3-7b:Q4")).not.toBeInTheDocument();
  });

  it("renders group headers when modelGroups and groupingMode=provider are provided", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gemma-4-12b:Q4"),
          sortedModels: [modelA, modelB],
          visibleModels: [modelA, modelB],
        }}
        groupingView={{ ...baseGroupingView, modelGroups: groups, groupingMode: "provider" }}
      />,
    );

    const headerEls = document.querySelectorAll(".sticky.top-0");
    expect(headerEls).toHaveLength(2);
    expect(headerEls[0].textContent).toContain("Gemma");
    expect(headerEls[1].textContent).toContain("Qwen");
    const stickyHeader = screen
      .getAllByTestId("model-select-group-header")
      .find((header) => header.className.includes("absolute"));
    expect(stickyHeader).toHaveAttribute("tabindex", "-1");
  });

  it("does not render group headers when groupingMode=none", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{
          ...baseModelData,
          selectedModel: trustedWireModelId("gemma-4-12b:Q4"),
          sortedModels: [modelA],
          visibleModels: [modelA],
        }}
        groupingView={{
          ...baseGroupingView,
          modelGroups: [{ key: "", label: "Gemma", models: [modelA] }],
          groupingMode: "none",
        }}
      />,
    );

    expect(screen.getAllByText("gemma-4-12b:Q4").length).toBeGreaterThan(0);
    expect(document.querySelectorAll(".sticky.top-0")).toHaveLength(0);
  });
});

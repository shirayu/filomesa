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
  Popover: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  PopoverTrigger: ({ children }: { children: React.ReactNode }) => <>{children}</>,
  PopoverContent: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

vi.mock("@/components/ModelAnnotationPopover", () => ({
  ModelAnnotationPopover: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

type MockVListProps = {
  children?: React.ReactNode | ((item: unknown, index: number) => React.ReactNode);
  data?: readonly unknown[];
  ssrCount?: number;
  "data-testid"?: string;
};

vi.mock("virtua", () => ({
  VList: ({ children, data, ssrCount, "data-testid": testId }: MockVListProps) => {
    const renderedChildren = typeof children === "function" ? data?.map(children) : children;
    return (
      <div data-testid={testId} data-ssr-count={ssrCount}>
        {renderedChildren}
      </div>
    );
  },
}));

vi.mock("./ModelSelectItem", () => ({
  ModelSelectItem: ({
    modelInfo,
    annotationControl,
    onSelect,
  }: {
    modelInfo: { model: ModelResponse };
    annotationControl?: React.ReactNode;
    onSelect?: (modelId: WireModelId) => void;
  }) => (
    <div>
      <button type="button" onClick={() => onSelect?.(modelInfo.model.id)}>
        {modelInfo.model.id}
      </button>
      {annotationControl}
    </div>
  ),
}));

const model: ModelResponse = {
  id: trustedWireModelId("gpt-4"),
  name: "GPT-4",
  created: 0,
  object: "model",
  owned_by: "test",
  canonical_model_key: trustedModelAnnotationKey("mk1:gpt-4:aaaaaaaa"),
  model_match_key: trustedModelMatchKey("mm1:gpt-4"),
};
const modelList = [
  model,
  ...Array.from({ length: 19 }, (_, index) => ({
    ...model,
    id: trustedWireModelId(`model-${index}`),
  })),
];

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
  getModelPreference: (_key: ModelAnnotationKey): ModelSetting | null => null,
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

describe("ModelSelect virtualization boundary", () => {
  it("selects a model and closes the Popover", () => {
    const handleModelValueChange = vi.fn();
    const handleSelectOpenChange = vi.fn();
    render(
      <ModelSelect
        {...baseProps}
        modelData={{ ...baseModelData, selectedModel: model.id, sortedModels: modelList, visibleModels: modelList }}
        selectionControl={{
          ...baseSelectionControl,
          handleModelValueChange,
          handleSelectOpenChange,
        }}
      />,
    );

    expect(screen.getByTestId("model-select-scroll-owner")).toHaveAttribute("data-ssr-count", "20");
    fireEvent.click(screen.getByRole("button", { name: "gpt-4" }));

    expect(handleModelValueChange).toHaveBeenCalledWith(model.id);
    expect(handleSelectOpenChange).toHaveBeenCalledWith(false);
  });

  it("renders the empty-filter row without model rows", () => {
    render(
      <ModelSelect
        {...baseProps}
        modelData={{ ...baseModelData, sortedModels: [model], visibleModels: [] }}
        filterView={{ ...baseFilterView, hasVisibleMatches: false }}
      />,
    );

    expect(screen.getByText("chat.models.filterEmpty")).toBeInTheDocument();
    expect(screen.getByTestId("model-select-virtual-row")).toHaveAttribute("data-row-kind", "empty");
  });
});

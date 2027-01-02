import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { trustedModelAnnotationKey, trustedModelMatchKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import { ModelLibraryTable } from "./ModelLibraryTable";

const modelItem = (name: string, available: boolean): ModelCatalogViewItem => {
  const canonicalModelKey = trustedModelAnnotationKey(`mk1:${name}:aaaaaaaaaaaa`);
  const modelMatchKey = trustedModelMatchKey(`mm1:${name}`);
  return {
    canonicalModelKey,
    modelMatchKey,
    displayName: name,
    available,
    annotation: null,
    labels: [],
    providerAppearances: [],
    providerNames: [],
    source: {
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
      display_name: name,
      available,
      provider_appearances: [],
    },
  };
};

const renderTable = (items: ModelCatalogViewItem[]) => {
  const selectedKeys = new Set(items.slice(0, 1).map((item) => item.canonicalModelKey));
  render(
    <ModelLibraryTable
      catalog={{ items, labelCatalog: { labels: [], labelGroups: [] }, totalCount: items.length }}
      headerControls={null}
      isLoading={false}
      onRefresh={vi.fn()}
      bulkSelection={{
        isBulkSelectionMode: true,
        selectedItemsCount: selectedKeys.size,
        selectedKeys,
        bulkLabelId: null,
        isSaving: false,
        onBulkLabelChange: vi.fn(),
        onApplyBulkLabel: vi.fn(),
        onBulkSelectionModeStart: vi.fn(),
        onBulkSelectionModeCancel: vi.fn(),
        onToggleSelected: vi.fn(),
        onToggleSelectAll: vi.fn(),
      }}
      annotation={{
        annotationOpenKey: null,
        onAnnotationOpenChange: vi.fn(),
        onSaveAnnotation: vi.fn(),
      }}
    />,
  );
};

describe("ModelLibraryTable virtualization", () => {
  it("keeps native table rows in the virtualized body and preserves row selection", () => {
    renderTable([modelItem("first", true), modelItem("second", false)]);

    const table = screen.getByRole("table");
    expect(table.querySelectorAll("tbody > tr")).toHaveLength(2);
    expect(screen.getAllByTestId("virtua-model-library-row")[0]).toHaveAttribute("data-model-key", expect.any(String));

    fireEvent.click(screen.getByRole("checkbox", { name: "Select second" }));
    expect(screen.getAllByTestId("virtua-model-library-row")).toHaveLength(2);
  });

  it("keeps the shared table container free of vertical scroll ownership", () => {
    renderTable([modelItem("first", true)]);

    const table = screen.getByRole("table");
    const container = table.closest('[data-slot="table-container"]');
    expect(container).not.toHaveAttribute("data-scroll-owner");
    expect(container).not.toHaveClass("max-h-[calc(100dvh-var(--page-chrome-offset,0px)-2rem)]", "overflow-auto");
    expect(container).toHaveAttribute("data-responsive-mode", "adaptive");
    expect(container).not.toHaveClass("overflow-x-auto");
    expect(container).toContainElement(table);
  });
});

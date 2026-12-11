import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { trustedModelAnnotationKey, trustedModelMatchKey } from "@/types/semantic-types.gen";
import type { ModelCatalogViewItem } from "../hooks/useModelCatalog";
import { SavedOnlyAnnotationsSection } from "./ModelTransferSavedOnlySection";

const savedOnlyItem = (): ModelCatalogViewItem => {
  const canonicalModelKey = trustedModelAnnotationKey("mk1:orphan:aaaaaaaaaaaa");
  const modelMatchKey = trustedModelMatchKey("mm1:orphan");
  return {
    canonicalModelKey,
    modelMatchKey,
    displayName: "Orphan model",
    available: false,
    annotation: { notes: "Saved notes" },
    labels: [],
    providerAppearances: [],
    providerNames: [],
    source: {
      canonical_model_key: canonicalModelKey,
      model_match_key: modelMatchKey,
      display_name: "Orphan model",
      available: false,
      provider_appearances: [],
    },
  };
};

describe("SavedOnlyAnnotationsSection virtualization", () => {
  it("clears the saved-only search through its owning filter callback", () => {
    const onSavedOnlyFilterChange = vi.fn();
    render(
      <SavedOnlyAnnotationsSection
        rows={{ savedOnlyItems: [savedOnlyItem()], totalSavedOnlyCount: 1, suggestionsBySourceKey: new Map() }}
        search={{ savedOnlyFilter: "orphan", onSavedOnlyFilterChange }}
        isLoading={false}
        isDeleting={false}
        bulkSelection={{
          isBulkSelectionMode: false,
          selectedSavedOnlyKeys: new Set(),
          onBulkSelectionModeChange: vi.fn(),
          onToggleSavedOnly: vi.fn(),
          onToggleSavedOnlySelectAll: vi.fn(),
        }}
        rowCommands={{ onCopy: vi.fn(), onDelete: vi.fn(), onReviewSuggestion: vi.fn() }}
      />,
    );

    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));

    expect(onSavedOnlyFilterChange).toHaveBeenCalledWith("");
  });

  it("keeps saved-only rows in a semantic virtualized table and preserves copy actions", () => {
    const item = savedOnlyItem();
    const onCopy = vi.fn();
    render(
      <SavedOnlyAnnotationsSection
        rows={{ savedOnlyItems: [item], totalSavedOnlyCount: 1, suggestionsBySourceKey: new Map() }}
        search={{ savedOnlyFilter: "", onSavedOnlyFilterChange: vi.fn() }}
        isLoading={false}
        isDeleting={false}
        bulkSelection={{
          isBulkSelectionMode: false,
          selectedSavedOnlyKeys: new Set(),
          onBulkSelectionModeChange: vi.fn(),
          onToggleSavedOnly: vi.fn(),
          onToggleSavedOnlySelectAll: vi.fn(),
        }}
        rowCommands={{ onCopy, onDelete: vi.fn(), onReviewSuggestion: vi.fn() }}
      />,
    );

    expect(screen.getByTestId("virtua-saved-only-row")).toHaveAttribute("data-model-key", item.canonicalModelKey);
    fireEvent.click(screen.getByRole("button", { name: "Copy" }));
    expect(onCopy).toHaveBeenCalledWith(item.canonicalModelKey);
  });

  it("keeps the shared table container free of vertical scroll ownership", () => {
    render(
      <SavedOnlyAnnotationsSection
        rows={{ savedOnlyItems: [savedOnlyItem()], totalSavedOnlyCount: 1, suggestionsBySourceKey: new Map() }}
        search={{ savedOnlyFilter: "", onSavedOnlyFilterChange: vi.fn() }}
        isLoading={false}
        isDeleting={false}
        bulkSelection={{
          isBulkSelectionMode: false,
          selectedSavedOnlyKeys: new Set(),
          onBulkSelectionModeChange: vi.fn(),
          onToggleSavedOnly: vi.fn(),
          onToggleSavedOnlySelectAll: vi.fn(),
        }}
        rowCommands={{ onCopy: vi.fn(), onDelete: vi.fn(), onReviewSuggestion: vi.fn() }}
      />,
    );

    const table = screen.getByRole("table");
    const container = table.closest('[data-slot="table-container"]');
    expect(container).not.toHaveAttribute("data-scroll-owner");
    expect(container).toHaveClass("overflow-x-auto");
  });
});

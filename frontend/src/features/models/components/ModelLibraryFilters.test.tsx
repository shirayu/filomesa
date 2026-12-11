import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import type { ModelLibraryFilters as ModelLibraryFilterState } from "../hooks/useModelLibraryView";
import { ModelLibraryFilters } from "./ModelLibraryFilters";

describe("ModelLibraryFilters", () => {
  it("clears the model library query without changing the other filters", async () => {
    const user = userEvent.setup();
    const filters: ModelLibraryFilterState = {
      query: "model",
      labelId: "all",
      provider: "all",
      annotation: "annotated",
      sort: "provider",
    };
    const onFiltersChange = vi.fn();
    render(
      <ModelLibraryFilters filters={filters} providerOptions={[]} labels={[]} onFiltersChange={onFiltersChange} />,
    );

    await user.click(screen.getByRole("button", { name: "Clear search" }));

    expect(onFiltersChange).toHaveBeenCalledWith({ ...filters, query: "" });
  });
});

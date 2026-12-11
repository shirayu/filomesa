import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { PaginationControls } from "./pagination-controls";

const labels = {
  resultsCount: (count: number) => `${count} results`,
  pageNumber: (page: number) => `Go to page ${page}`,
  ellipsis: "More pages",
  first: "First",
  previous: "Previous",
  next: "Next",
  last: "Last",
};

const renderControls = (overrides: Partial<React.ComponentProps<typeof PaginationControls>> = {}) => {
  const props = {
    totalPages: 5,
    page: 2,
    isDisabled: false,
    totalCount: 50,
    onChange: vi.fn(),
    labels,
    ...overrides,
  };
  return { onChange: props.onChange, ...render(<PaginationControls {...props} />) };
};

describe("PaginationControls", () => {
  it("displays total count and current page info", () => {
    renderControls({ totalCount: 42, page: 1, totalPages: 5 });
    expect(screen.getByText(/42 results/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Go to page 2" })).toHaveAttribute("aria-current", "page");
  });

  it("calls onChange with previous page on prev button click", async () => {
    const user = userEvent.setup();
    const { onChange } = renderControls({ page: 2, totalPages: 5 });
    await user.click(screen.getByRole("button", { name: "Previous" }));
    expect(onChange).toHaveBeenCalledWith(1);
  });

  it("calls onChange with next page on next button click", async () => {
    const user = userEvent.setup();
    const { onChange } = renderControls({ page: 2, totalPages: 5 });
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(onChange).toHaveBeenCalledWith(3);
  });

  it("disables prev button on first page", () => {
    renderControls({ page: 0, totalPages: 5 });
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
  });

  it("disables next button on last page", () => {
    renderControls({ page: 4, totalPages: 5 });
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("disables all buttons while searching", () => {
    renderControls({ page: 2, totalPages: 5, isDisabled: true });
    for (const btn of screen.getAllByRole("button")) {
      expect(btn).toBeDisabled();
    }
  });

  it("shows first/last buttons when totalPages >= 3", () => {
    renderControls({ totalPages: 3 });
    expect(screen.getByRole("button", { name: "First" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Last" })).toBeInTheDocument();
  });

  it("shows direct page buttons and ellipses for large page counts", () => {
    renderControls({ totalPages: 9, page: 7 });
    expect(screen.getByRole("button", { name: "Go to page 8" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("button", { name: "Go to page 9" })).toBeInTheDocument();
    expect(screen.getAllByText("…")).toHaveLength(1);
  });

  it("shows all page items through seven pages and switches to ellipses above that", () => {
    const { rerender } = renderControls({ totalPages: 7, page: 3 });
    expect(screen.getAllByRole("button", { name: /^Go to page/ })).toHaveLength(7);
    expect(screen.queryByText("…")).not.toBeInTheDocument();

    rerender(
      <PaginationControls
        totalPages={8}
        page={3}
        isDisabled={false}
        totalCount={50}
        onChange={vi.fn()}
        labels={labels}
      />,
    );
    expect(screen.getByText("…")).toBeInTheDocument();
  });

  it("hides first/last buttons when totalPages < 3", () => {
    renderControls({ totalPages: 2 });
    expect(screen.queryByRole("button", { name: "First" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Last" })).not.toBeInTheDocument();
  });

  it("keeps the current page within the available page range", () => {
    renderControls({ page: 99, totalPages: 1 });
    expect(screen.getByRole("button", { name: "Go to page 1" })).toHaveAttribute("aria-current", "page");
    expect(screen.getByRole("button", { name: "Previous" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Next" })).toBeDisabled();
  });

  it("calls onChange with 0 on first button click", async () => {
    const user = userEvent.setup();
    const { onChange } = renderControls({ page: 3, totalPages: 5 });
    await user.click(screen.getByRole("button", { name: "First" }));
    expect(onChange).toHaveBeenCalledWith(0);
  });

  it("calls onChange with last page on last button click", async () => {
    const user = userEvent.setup();
    const { onChange } = renderControls({ page: 1, totalPages: 5 });
    await user.click(screen.getByRole("button", { name: "Last" }));
    expect(onChange).toHaveBeenCalledWith(4);
  });
});

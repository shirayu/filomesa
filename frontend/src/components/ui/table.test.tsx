import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { Button } from "./button";
import { Checkbox } from "./checkbox";
import {
  FilterableTableHead,
  SelectableTableRow,
  SortableTableHead,
  Table,
  TableBody,
  TableCell,
  TableFooter,
  TableHeader,
  TableRow,
} from "./table";

function renderHeader(sortDirection: "asc" | "desc" | null, onSort: () => void) {
  return render(
    <Table>
      <TableHeader>
        <TableRow>
          <SortableTableHead sortDirection={sortDirection} onSort={onSort}>
            Name
          </SortableTableHead>
        </TableRow>
      </TableHeader>
      <TableBody />
    </Table>,
  );
}

const filterOptions = [
  { value: "all", label: "All" },
  { value: "a", label: "Option A" },
  { value: "b", label: "Option B" },
];

function renderFilterableHeader(value: string, onValueChange: (value: string) => void) {
  return render(
    <Table>
      <TableHeader>
        <TableRow>
          <FilterableTableHead value={value} onValueChange={onValueChange} options={filterOptions} filterLabel="Filter">
            Column
          </FilterableTableHead>
        </TableRow>
      </TableHeader>
      <TableBody />
    </Table>,
  );
}

describe("SortableTableHead", () => {
  it("calls onSort when clicked", async () => {
    const user = userEvent.setup();
    const onSort = vi.fn();
    renderHeader(null, onSort);

    await user.click(screen.getByRole("button", { name: "Name" }));

    expect(onSort).toHaveBeenCalled();
  });

  it("sets aria-sort to none when not the active sort column", () => {
    renderHeader(null, vi.fn());

    expect(screen.getByRole("columnheader", { name: "Name" })).toHaveAttribute("aria-sort", "none");
  });

  it("sets aria-sort to ascending when sorted ascending", () => {
    renderHeader("asc", vi.fn());

    expect(screen.getByRole("columnheader", { name: "Name" })).toHaveAttribute("aria-sort", "ascending");
  });

  it("sets aria-sort to descending when sorted descending", () => {
    renderHeader("desc", vi.fn());

    expect(screen.getByRole("columnheader", { name: "Name" })).toHaveAttribute("aria-sort", "descending");
  });
});

describe("Table", () => {
  it("keeps semantic border colors on shared header, row, and footer primitives", () => {
    render(
      <Table>
        <TableHeader>
          <TableRow>
            <TableCell>Header</TableCell>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell>Body</TableCell>
          </TableRow>
        </TableBody>
        <TableFooter>
          <TableRow>
            <TableCell>Footer</TableCell>
          </TableRow>
        </TableFooter>
      </Table>,
    );

    const table = screen.getByRole("table");
    expect(table.querySelector("thead")).toHaveClass("[&_tr]:border-b", "[&_tr]:border-border");
    expect(table.querySelector("tbody tr")).toHaveClass("border-b", "border-border");
    expect(table.querySelector("tfoot")).toHaveClass("border-t", "border-border");
  });

  it("contains wide tables in a local horizontal scroll surface without losing table semantics", () => {
    render(
      <Table>
        <TableHeader>
          <TableRow>
            <th>Column</th>
          </TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableCell className="min-w-[320px]">Value</TableCell>
          </TableRow>
        </TableBody>
      </Table>,
    );

    const table = screen.getByRole("table");
    const container = table.closest('[data-slot="table-container"]');

    expect(container).toHaveClass("min-w-0", "overflow-x-auto");
    expect(table).toHaveClass("min-w-max");
    expect(container).toContainElement(table);
    expect(container).toHaveAttribute("data-responsive-mode", "scroll");
  });

  it("keeps sticky headers without making the table container a vertical scroll owner", () => {
    render(
      <Table stickyHeader>
        <TableHeader>
          <TableRow>
            <th>Column</th>
          </TableRow>
        </TableHeader>
        <TableBody />
      </Table>,
    );

    const table = screen.getByRole("table");
    const container = table.closest('[data-slot="table-container"]');

    expect(container).not.toHaveClass("max-h-[calc(100dvh-var(--page-chrome-offset,0px)-2rem)]", "overflow-auto");
    expect(container).not.toHaveClass("overflow-y-auto", "overflow-y-scroll");
    expect(container).not.toHaveAttribute("data-scroll-owner");
    expect(container).toHaveClass("[&_th]:sticky");
  });

  it.each(["fit", "adaptive"] as const)("uses the %s mode without horizontal scrolling", (responsiveMode) => {
    render(
      <Table responsiveMode={responsiveMode}>
        <TableHeader>
          <TableRow>
            <th>Column</th>
          </TableRow>
        </TableHeader>
        <TableBody />
      </Table>,
    );

    const table = screen.getByRole("table");
    const container = table.closest('[data-slot="table-container"]');
    expect(table).toHaveClass("table-fixed", "min-w-0");
    expect(table).not.toHaveClass("min-w-max");
    expect(container).not.toHaveClass("overflow-x-hidden", "overflow-x-auto");
    expect(container).toHaveAttribute("data-responsive-mode", responsiveMode);
  });

  it("selects from row cells while excluding controls and supporting keyboard activation", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const onCheckboxChange = vi.fn();
    render(
      <Table>
        <TableBody>
          <SelectableTableRow selected={false} onSelect={onSelect}>
            <TableCell>Daily</TableCell>
            <TableCell>
              <Button type="button">Action</Button>
              <Checkbox aria-label="Select Daily" checked={false} onCheckedChange={onCheckboxChange} />
            </TableCell>
          </SelectableTableRow>
        </TableBody>
      </Table>,
    );

    const row = screen.getByRole("row", { name: "Daily Action Select Daily" });
    expect(row).toHaveAttribute("tabindex", "0");
    await user.click(screen.getByText("Daily"));
    expect(onSelect).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: "Action" }));
    await user.click(screen.getByRole("checkbox", { name: "Select Daily" }));
    expect(onSelect).toHaveBeenCalledTimes(1);
    expect(onCheckboxChange).toHaveBeenCalledTimes(1);

    row.focus();
    await user.keyboard("{Enter}");
    await user.keyboard(" ");
    expect(onSelect).toHaveBeenCalledTimes(3);
  });
});

describe("FilterableTableHead", () => {
  it("opens a menu of options when clicked", async () => {
    const user = userEvent.setup();
    renderFilterableHeader("all", vi.fn());

    await user.click(screen.getByRole("button", { name: "Filter" }));

    expect(screen.getByRole("menuitemradio", { name: "Option A" })).toBeInTheDocument();
    expect(screen.getByRole("menuitemradio", { name: "Option B" })).toBeInTheDocument();
  });

  it("calls onValueChange when an option is selected", async () => {
    const user = userEvent.setup();
    const onValueChange = vi.fn();
    renderFilterableHeader("all", onValueChange);

    await user.click(screen.getByRole("button", { name: "Filter" }));
    await user.click(screen.getByRole("menuitemradio", { name: "Option A" }));

    expect(onValueChange).toHaveBeenCalledWith("a");
  });

  it("uses filterLabel as the trigger button's accessible name, overriding visible child text", () => {
    renderFilterableHeader("all", vi.fn());

    expect(screen.getByRole("button", { name: "Filter" })).toBeInTheDocument();
  });

  it("highlights the filter icon when a non-default value is active", () => {
    const { container: defaultContainer } = renderFilterableHeader("all", vi.fn());
    const defaultIcon = defaultContainer.querySelector("svg");
    expect(defaultIcon).toHaveClass("text-muted-foreground/60");

    const { container: filteredContainer } = renderFilterableHeader("a", vi.fn());
    const filteredIcon = filteredContainer.querySelector("svg");
    expect(filteredIcon).toHaveClass("fill-current", "text-foreground");
  });
});

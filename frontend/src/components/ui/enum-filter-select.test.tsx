import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { EnumFilterSelect } from "./enum-filter-select";
import { SelectContent, SelectItem, SelectTrigger, SelectValue, TypedSelect } from "./select";

const options = [
  { value: "all", label: "All" },
  { value: "a", label: "Option A" },
  { value: "b", label: "Option B" },
];

describe("EnumFilterSelect", () => {
  it("renders a visible label when provided", () => {
    render(
      <EnumFilterSelect
        label="Status filter"
        ariaLabel="Status filter"
        value="all"
        onValueChange={vi.fn()}
        options={options}
      />,
    );

    expect(screen.getByText("Status filter")).toBeInTheDocument();
  });

  it("does not render a visible label when omitted", () => {
    render(<EnumFilterSelect ariaLabel="Status filter" value="all" onValueChange={vi.fn()} options={options} />);

    expect(screen.queryByText("Status filter")).not.toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Status filter" })).toBeInTheDocument();
  });

  it("calls onValueChange when an option is selected", async () => {
    const user = userEvent.setup();
    const onValueChange = vi.fn();
    render(<EnumFilterSelect ariaLabel="Status filter" value="all" onValueChange={onValueChange} options={options} />);

    await user.click(screen.getByRole("combobox", { name: "Status filter" }));
    await user.click(screen.getByRole("option", { name: "Option A" }));

    expect(onValueChange).toHaveBeenCalledWith("a");
  });

  it("shows the placeholder when provided", () => {
    render(
      <EnumFilterSelect
        ariaLabel="Target"
        value="all"
        onValueChange={vi.fn()}
        options={[{ value: "all", label: "All" }]}
        placeholder="Choose a target"
      />,
    );

    expect(screen.getByRole("combobox", { name: "Target" })).toBeInTheDocument();
  });
});

describe("TypedSelect", () => {
  it("rejects a value outside its closed vocabulary", async () => {
    const user = userEvent.setup();
    const onValueChange = vi.fn();
    render(
      <TypedSelect allowedValues={["known"] as const} value="known" onValueChange={onValueChange}>
        <SelectTrigger aria-label="Typed value">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="known">Known</SelectItem>
          <SelectItem value="unknown">Unknown</SelectItem>
        </SelectContent>
      </TypedSelect>,
    );

    await user.click(screen.getByRole("combobox", { name: "Typed value" }));
    await user.click(screen.getByRole("option", { name: "Unknown" }));

    expect(onValueChange).not.toHaveBeenCalled();
  });
});

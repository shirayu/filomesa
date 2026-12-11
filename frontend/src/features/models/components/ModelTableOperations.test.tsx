import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { ModelTableOperationsHeader, ModelTableSelectionActionBar } from "./ModelTableOperations";

describe("ModelTableOperations", () => {
  it("renders table title, result summary, controls, and primary action together", async () => {
    const user = userEvent.setup();
    const onPrimaryAction = vi.fn();

    render(
      <ModelTableOperationsHeader
        title="Models"
        description="Manage saved annotations."
        resultSummary="2 of 4 models"
        primaryAction={{ label: "Bulk labels", onClick: onPrimaryAction }}
      >
        <label htmlFor="table-search">Search</label>
        <input id="table-search" />
      </ModelTableOperationsHeader>,
    );

    expect(screen.getByRole("heading", { name: "Models" })).toBeInTheDocument();
    expect(screen.getByText("2 of 4 models")).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Search" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Bulk labels" }));

    expect(onPrimaryAction).toHaveBeenCalledTimes(1);
  });

  it("renders a primary switch instead of a button when provided", async () => {
    const user = userEvent.setup();
    const onCheckedChange = vi.fn();

    render(
      <ModelTableOperationsHeader
        title="Models"
        resultSummary="2 of 4 models"
        primarySwitch={{ label: "Bulk label mode", checked: false, onCheckedChange }}
      >
        <span />
      </ModelTableOperationsHeader>,
    );

    const toggle = screen.getByRole("switch", { name: "Bulk label mode" });
    expect(toggle).not.toBeChecked();

    await user.click(toggle);

    expect(onCheckedChange).toHaveBeenCalledWith(true);
  });

  it("keeps selected count and available bulk actions visible in selection mode", async () => {
    const user = userEvent.setup();
    const onApply = vi.fn();

    render(
      <ModelTableSelectionActionBar modeLabel="Bulk label mode" selectedCountLabel="3 selected">
        <button type="button" onClick={onApply}>
          Add label
        </button>
      </ModelTableSelectionActionBar>,
    );

    expect(screen.getByText("Bulk label mode")).toBeInTheDocument();
    expect(screen.getByText("3 selected")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Add label" }));

    expect(onApply).toHaveBeenCalledTimes(1);
  });
});

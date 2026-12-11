import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { ClearableSearchInput } from "./clearable-search-input";

const ControlledSearchInput = () => {
  const [value, setValue] = useState("");
  return <ClearableSearchInput aria-label="Search" value={value} onValueChange={setValue} />;
};

describe("ClearableSearchInput", () => {
  it("hides the clear action when empty and clears the value while keeping input focus", async () => {
    const user = userEvent.setup();
    render(<ControlledSearchInput />);

    const input = screen.getByRole("textbox", { name: "Search" });
    expect(screen.queryByRole("button", { name: "Clear search" })).not.toBeInTheDocument();

    await user.type(input, "models");
    expect(screen.getByRole("button", { name: "Clear search" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Clear search" }));

    expect(input).toHaveValue("");
    expect(input).toHaveFocus();
    expect(screen.queryByRole("button", { name: "Clear search" })).not.toBeInTheDocument();
  });
});

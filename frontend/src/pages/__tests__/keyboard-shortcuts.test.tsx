import { describe, expect, it } from "vitest";
import { render, screen } from "@/test/utils/test-utils";
import { KeyboardShortcutsPage } from "../keyboard-shortcuts";

/**
 * Regression coverage for the shared body UI contract: the fixed page and the
 * sidebar/Ctrl+/ modal both render KeyboardShortcutsContent, so any change to
 * that shared component (including a future move to PageState/PageSection)
 * shows up identically in both places without a second body UI to maintain.
 */
describe("KeyboardShortcutsPage", () => {
  it("renders the shared KeyboardShortcutsContent", () => {
    render(<KeyboardShortcutsPage />);

    expect(screen.getByText("Show keyboard shortcuts")).toBeInTheDocument();
    expect(screen.getAllByText("/", { selector: "kbd" }).length).toBeGreaterThanOrEqual(1);
  });
});

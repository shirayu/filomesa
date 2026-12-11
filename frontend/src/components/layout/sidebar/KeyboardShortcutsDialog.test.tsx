import { describe, expect, it } from "vitest";
import { fireEvent, render, screen, waitFor } from "@/test/utils/test-utils";
import { KeyboardShortcutsDialog } from "./KeyboardShortcutsDialog";

describe("KeyboardShortcutsDialog", () => {
  it("opens dialog when the keyboard shortcut is pressed", async () => {
    render(<KeyboardShortcutsDialog />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    fireEvent.keyDown(document, { key: "/", ctrlKey: true });

    await waitFor(() => {
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });
    expect(screen.getByText("Keyboard shortcuts")).toBeInTheDocument();
  });

  it("shows the shortcut entry for opening the dialog", () => {
    render(<KeyboardShortcutsDialog />);

    fireEvent.click(screen.getByTitle("Keyboard shortcuts"));

    expect(screen.getByText("Show keyboard shortcuts")).toBeInTheDocument();
    expect(screen.getAllByText("/", { selector: "kbd" }).length).toBeGreaterThanOrEqual(1);
  });

  it("renders ArrowDown as a down arrow symbol", () => {
    render(<KeyboardShortcutsDialog />);

    fireEvent.click(screen.getByTitle("Keyboard shortcuts"));

    expect(screen.getAllByText("\u2193", { selector: "kbd" }).length).toBeGreaterThanOrEqual(1);
  });

  it("shows save edited message shortcut entry", () => {
    render(<KeyboardShortcutsDialog />);

    fireEvent.click(screen.getByTitle("Keyboard shortcuts"));

    expect(screen.getByText("Save edited message")).toBeInTheDocument();
    expect(screen.getAllByText("Enter", { selector: "kbd" }).length).toBeGreaterThanOrEqual(1);
  });
});

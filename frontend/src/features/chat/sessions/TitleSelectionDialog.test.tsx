import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactElement } from "react";
import { MemoryRouter } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { TitleSelectionPopover } from "./TitleSelectionDialog";

const renderWithRouter = (ui: ReactElement) => render(ui, { wrapper: MemoryRouter });

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("TitleSelectionPopover", () => {
  const mockTitles = ["Title One", "Title Two", "Title Three"];
  const mockOnSelect = vi.fn();
  const mockOnOpenChange = vi.fn();
  const mockOnRegenerate = vi.fn();

  it("renders all title options when open", () => {
    renderWithRouter(
      <TitleSelectionPopover
        open={true}
        onOpenChange={mockOnOpenChange}
        titles={mockTitles}
        onSelect={mockOnSelect}
        onRegenerate={mockOnRegenerate}
      >
        <button type="button">Trigger</button>
      </TitleSelectionPopover>,
    );

    for (const title of mockTitles) {
      expect(screen.getByText(title)).toBeInTheDocument();
    }
  });

  it("calls onSelect and closes popover when a title is clicked", async () => {
    const user = userEvent.setup();

    renderWithRouter(
      <TitleSelectionPopover
        open={true}
        onOpenChange={mockOnOpenChange}
        titles={mockTitles}
        onSelect={mockOnSelect}
        onRegenerate={mockOnRegenerate}
      >
        <button type="button">Trigger</button>
      </TitleSelectionPopover>,
    );

    await user.click(screen.getByText("Title Two"));

    expect(mockOnSelect).toHaveBeenCalledWith("Title Two");
    expect(mockOnOpenChange).toHaveBeenCalledWith(false);
  });

  it("renders popover title and regenerate button", () => {
    renderWithRouter(
      <TitleSelectionPopover
        open={true}
        onOpenChange={mockOnOpenChange}
        titles={mockTitles}
        onSelect={mockOnSelect}
        onRegenerate={mockOnRegenerate}
      >
        <button type="button">Trigger</button>
      </TitleSelectionPopover>,
    );

    expect(screen.getByText("chat.sessions.selectTitlePrompt")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "chat.sessions.regenerateTitles" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "chat.sessions.titleGenerationSettings" })).toHaveAttribute(
      "target",
      "_blank",
    );
  });

  it("calls onRegenerate when regenerate button is clicked", async () => {
    const user = userEvent.setup();

    renderWithRouter(
      <TitleSelectionPopover
        open={true}
        onOpenChange={mockOnOpenChange}
        titles={mockTitles}
        onSelect={mockOnSelect}
        onRegenerate={mockOnRegenerate}
      >
        <button type="button">Trigger</button>
      </TitleSelectionPopover>,
    );

    await user.click(screen.getByRole("button", { name: "chat.sessions.regenerateTitles" }));

    expect(mockOnRegenerate).toHaveBeenCalled();
  });

  it("keeps selection and regeneration inert while persisted mutations are unavailable", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const onRegenerate = vi.fn();
    const onOpenChange = vi.fn();

    const { rerender } = renderWithRouter(
      <TitleSelectionPopover
        open={true}
        onOpenChange={onOpenChange}
        titles={mockTitles}
        onSelect={onSelect}
        onRegenerate={onRegenerate}
      >
        <button type="button">Trigger</button>
      </TitleSelectionPopover>,
    );

    const titleButton = screen.getByRole("button", { name: "Title Two" });
    const regenerateButton = screen.getByRole("button", { name: "chat.sessions.regenerateTitles" });
    expect(titleButton).toBeEnabled();
    expect(regenerateButton).toBeEnabled();

    rerender(
      <TitleSelectionPopover
        open={true}
        onOpenChange={onOpenChange}
        titles={mockTitles}
        onSelect={onSelect}
        onRegenerate={onRegenerate}
        availability={{ persistedMutationUnavailableReason: "Review the newer chat update first." }}
      >
        <button type="button">Trigger</button>
      </TitleSelectionPopover>,
    );

    expect(titleButton).toBeDisabled();
    expect(regenerateButton).toBeDisabled();

    await user.click(titleButton);
    await user.click(regenerateButton);

    expect(onSelect).not.toHaveBeenCalled();
    expect(onRegenerate).not.toHaveBeenCalled();
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Title Two" })).toBeInTheDocument();
  });
});

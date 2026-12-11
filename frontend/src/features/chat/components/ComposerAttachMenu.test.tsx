import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ComposerAttachMenu } from "./ComposerAttachMenu";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("ComposerAttachMenu", () => {
  it("shows loading state and disables attachment input while settings load", () => {
    render(<ComposerAttachMenu onFilesSelected={vi.fn()} attachmentAction={{ loading: true }} />);

    const trigger = screen.getByRole("button", { name: "chat.attachment.addMenu" });
    const input = document.querySelector<HTMLInputElement>("#file-attachment-input");

    expect(trigger).toBeDisabled();
    expect(trigger).toHaveAttribute("title", "chat.attachment.loading");
    expect(trigger).toHaveAttribute("aria-busy", "true");
    expect(input).toBeDisabled();
  });

  it("reports closed when unmounted while the menu is open", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const view = render(<ComposerAttachMenu onFilesSelected={vi.fn()} onOpenChange={onOpenChange} />);

    await user.click(screen.getByRole("button", { name: "chat.attachment.addMenu" }));
    expect(onOpenChange).toHaveBeenLastCalledWith(true);

    onOpenChange.mockClear();
    view.unmount();

    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("never offers a Decision item in the action menu", async () => {
    const user = userEvent.setup();
    render(<ComposerAttachMenu onFilesSelected={vi.fn()} />);

    await user.click(screen.getByRole("button", { name: "chat.attachment.addMenu" }));

    expect(screen.queryByRole("menuitem", { name: "chat.decision.menuItem" })).not.toBeInTheDocument();
  });

  it("restricts the file picker to images for Decision inputs", () => {
    const { rerender } = render(<ComposerAttachMenu onFilesSelected={vi.fn()} imagesOnly />);
    const accept = screen.getByTestId("file-attachment-input").getAttribute("accept") ?? "";
    expect(accept).not.toContain("text/*");
    expect(accept.split(",").every((type) => type.startsWith("image/"))).toBe(true);

    rerender(<ComposerAttachMenu onFilesSelected={vi.fn()} />);
    expect(screen.getByTestId("file-attachment-input").getAttribute("accept")).toContain("text/*");
  });
});

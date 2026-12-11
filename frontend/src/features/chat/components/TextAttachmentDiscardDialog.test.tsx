import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { TextAttachmentDiscardDialog } from "./TextAttachmentDiscardDialog";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

describe("TextAttachmentDiscardDialog", () => {
  it("renders nothing when closed", () => {
    render(<TextAttachmentDiscardDialog open={false} onOpenChange={vi.fn()} onDiscard={vi.fn()} />);

    expect(screen.queryByText("chat.attachment.editor.discardTitle")).not.toBeInTheDocument();
  });

  it("shows the title, message, and both actions when open", () => {
    render(<TextAttachmentDiscardDialog open onOpenChange={vi.fn()} onDiscard={vi.fn()} />);

    expect(screen.getByText("chat.attachment.editor.discardTitle")).toBeInTheDocument();
    expect(screen.getByText("chat.attachment.editor.discardMessage")).toBeInTheDocument();
    expect(screen.getByText("chat.attachment.editor.discardCancel")).toBeInTheDocument();
    expect(screen.getByText("chat.attachment.editor.discardConfirm")).toBeInTheDocument();
  });

  it("calls onDiscard when the confirm action is clicked", async () => {
    const user = userEvent.setup();
    const onDiscard = vi.fn();
    render(<TextAttachmentDiscardDialog open onOpenChange={vi.fn()} onDiscard={onDiscard} />);

    await user.click(screen.getByText("chat.attachment.editor.discardConfirm"));

    expect(onDiscard).toHaveBeenCalledTimes(1);
  });

  it("calls onOpenChange(false) when Cancel (keep editing) is clicked, without calling onDiscard", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    const onDiscard = vi.fn();
    render(<TextAttachmentDiscardDialog open onOpenChange={onOpenChange} onDiscard={onDiscard} />);

    await user.click(screen.getByText("chat.attachment.editor.discardCancel"));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(onDiscard).not.toHaveBeenCalled();
  });
});

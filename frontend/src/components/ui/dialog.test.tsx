import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { useState } from "react";
import { describe, expect, it } from "vitest";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";

const StatefulDialog = ({ headerActions }: { headerActions?: ReactNode }) => {
  const [open, setOpen] = useState(true);

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogContent headerActions={headerActions}>
        <DialogHeader>
          <DialogTitle>Dialog title</DialogTitle>
        </DialogHeader>
        <p>Dialog body</p>
        <button type="button">Body action</button>
      </DialogContent>
    </Dialog>
  );
};

describe("DialogContent", () => {
  it("renders header actions in the same row as the close button", () => {
    render(<StatefulDialog headerActions={<button type="button">Custom action</button>} />);

    const customAction = screen.getByRole("button", { name: "Custom action" });
    const closeButton = screen.getByRole("button", { name: "Close" });

    expect(customAction.parentElement).toBe(closeButton.parentElement);
    expect(closeButton.parentElement).toHaveClass("absolute", "right-4", "top-4", "flex", "items-center", "gap-1");
    expect(screen.getByRole("dialog")).toHaveClass("modal-viewport", "inset-0", "m-auto", "overflow-hidden");
    expect(screen.getByRole("dialog").querySelector('[data-slot="dialog-header"]')).toHaveClass("pr-24");
  });

  it("keeps the default close button accessible and functional without extra header actions", async () => {
    const user = userEvent.setup();
    render(<StatefulDialog />);

    expect(screen.getByRole("dialog")).toHaveClass("modal-viewport");
    expect(screen.getByRole("dialog").querySelector('[data-slot="dialog-header"]')).not.toHaveClass("pr-24");

    await user.click(screen.getByRole("button", { name: "Close" }));

    expect(screen.queryByText("Dialog body")).not.toBeInTheDocument();
  });

  it("keeps header actions before dialog body controls in DOM and tab order", async () => {
    const user = userEvent.setup();
    render(<StatefulDialog headerActions={<button type="button">Custom action</button>} />);

    const customAction = screen.getByRole("button", { name: "Custom action" });
    const closeButton = screen.getByRole("button", { name: "Close" });
    const bodyAction = screen.getByRole("button", { name: "Body action" });

    expect(customAction.compareDocumentPosition(bodyAction)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
    expect(closeButton.compareDocumentPosition(bodyAction)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);

    customAction.focus();
    await user.tab();
    expect(closeButton).toHaveFocus();

    await user.tab();
    expect(bodyAction).toHaveFocus();
  });
});

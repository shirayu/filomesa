import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { Info, Save, Trash2 } from "lucide-react";
import { describe, expect, it, vi } from "vitest";
import { IntentAlertDialog } from "./intent-alert-dialog";

type IntentAlertDialogProps = React.ComponentProps<typeof IntentAlertDialog>;

type IntentAlertDialogOverrides = {
  state?: Partial<IntentAlertDialogProps["state"]>;
  content?: Partial<IntentAlertDialogProps["content"]>;
  actions?: Partial<IntentAlertDialogProps["actions"]>;
};

const renderDialog = (overrides: IntentAlertDialogOverrides = {}) => {
  const props: React.ComponentProps<typeof IntentAlertDialog> = {
    state: {
      open: true,
      onOpenChange: vi.fn(),
      ...overrides.state,
    },
    content: {
      intent: "info",
      icon: Info,
      title: "Confirm action",
      description: "Review the consequences.",
      cancelLabel: "Cancel",
      ...overrides.content,
    },
    actions: {
      primary: { label: "Delete", icon: Trash2, onClick: vi.fn(), variant: "destructive" },
      ...overrides.actions,
    },
  };
  render(<IntentAlertDialog {...props} />);
  return props;
};

describe("IntentAlertDialog", () => {
  it("associates the title and description with the alert dialog", () => {
    renderDialog();
    expect(screen.getByRole("alertdialog")).toHaveAccessibleName("Confirm action");
    expect(screen.getByRole("alertdialog")).toHaveAccessibleDescription("Review the consequences.");
  });

  it.each(["info", "warning", "destructive"] as const)("renders the %s intent style", (intent) => {
    renderDialog({ content: { intent } });
    expect(screen.getByTestId(`intent-${intent}`)).toBeInTheDocument();
  });

  it("renders cancel, secondary, and primary in DOM order", () => {
    renderDialog({
      actions: {
        secondary: { label: "Save", icon: Save, onClick: vi.fn(), variant: "outline" },
      },
    });
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual(["Cancel", "Save", "Delete"]);
  });

  it("keeps cancel and secondary actions neutral while preserving semantic primary variants", () => {
    renderDialog({
      actions: {
        primary: { label: "Delete", icon: Trash2, onClick: vi.fn(), variant: "destructive" },
        secondary: { label: "Save", icon: Save, onClick: vi.fn(), variant: "outline" },
      },
    });

    expect(screen.getByRole("button", { name: "Cancel" })).toHaveClass("border");
    expect(screen.getByRole("button", { name: "Save" })).toHaveClass("border");
    expect(screen.getByRole("button", { name: "Delete" })).toHaveClass("bg-destructive");
  });

  it("does not close automatically when an action is clicked", async () => {
    const user = userEvent.setup();
    const props = renderDialog();
    await user.click(screen.getByRole("button", { name: "Delete" }));
    expect(props.actions.primary.onClick).toHaveBeenCalledOnce();
    expect(props.state.onOpenChange).not.toHaveBeenCalled();
  });

  it("disables every action and shows a text loading state while busy", () => {
    renderDialog({
      actions: {
        secondary: {
          label: "Save",
          variant: "outline",
          loadingLabel: "Saving...",
          loading: true,
          onClick: vi.fn(),
        },
      },
    });
    expect(screen.getByRole("button", { name: "Saving..." })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeDisabled();
  });

  it("closes through the cancel action", async () => {
    const user = userEvent.setup();
    const props = renderDialog();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(props.state.onOpenChange).toHaveBeenCalledWith(false);
  });
});

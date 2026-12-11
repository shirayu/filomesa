import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { DeleteMessageDialog } from "./DeleteMessageDialog";

describe("DeleteMessageDialog", () => {
  const mockOnOpenChange = vi.fn();
  const mockOnConfirm = vi.fn();

  const defaultProps = {
    open: true,
    mode: "branch" as const,
    onOpenChange: mockOnOpenChange,
    onConfirm: mockOnConfirm,
    isDeleting: false,
  };

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("renders dialog with title and description", () => {
    render(<DeleteMessageDialog {...defaultProps} />);

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(screen.getByText("Delete branch")).toBeInTheDocument();
    expect(screen.getByText(/This message and all its replies/)).toBeInTheDocument();
  });

  it("calls onOpenChange when cancel button is clicked", async () => {
    const user = userEvent.setup();
    render(<DeleteMessageDialog {...defaultProps} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    await user.click(cancelButton);

    expect(mockOnOpenChange).toHaveBeenCalledWith(false);
    expect(mockOnConfirm).not.toHaveBeenCalled();
  });

  it("calls onConfirm when confirm button is clicked", async () => {
    const user = userEvent.setup();
    render(<DeleteMessageDialog {...defaultProps} />);

    const confirmButton = screen.getByRole("button", { name: "Delete" });
    await user.click(confirmButton);

    expect(mockOnConfirm).toHaveBeenCalledTimes(1);
    expect(mockOnOpenChange).not.toHaveBeenCalled();
  });

  it("disables buttons when isDeleting is true", () => {
    render(<DeleteMessageDialog {...defaultProps} isDeleting={true} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const confirmButton = screen.getByRole("button", { name: "Deleting..." });

    expect(cancelButton).toBeDisabled();
    expect(confirmButton).toBeDisabled();
  });

  it("disables confirmation and explains canonical recovery without blocking Cancel", () => {
    render(
      <DeleteMessageDialog
        {...defaultProps}
        persistedMutationUnavailableReason="Review the newer chat update before changing this chat."
      />,
    );

    expect(screen.getByText("Review the newer chat update before changing this chat.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();
  });

  it("shows deleting state text when isDeleting is true", () => {
    render(<DeleteMessageDialog {...defaultProps} isDeleting={true} />);

    expect(screen.getByText("Deleting...")).toBeInTheDocument();
    expect(screen.queryByText("Delete")).not.toBeInTheDocument();
  });

  it("does not render when open is false", () => {
    render(<DeleteMessageDialog {...defaultProps} open={false} />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

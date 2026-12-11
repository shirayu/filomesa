import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { DeleteSessionDialog } from "./DeleteSessionDialog";
import * as useChatSessionQueriesModule from "./useChatSessionQueries";

const mockHandleSuccess = vi.fn();

vi.mock("./useChatSessionQueries", () => ({
  useDeleteChatSession: vi.fn(),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleSuccess: mockHandleSuccess,
    handleError: vi.fn(),
  }),
}));

describe("DeleteSessionDialog", () => {
  const mockUseDeleteChatSession = vi.mocked(useChatSessionQueriesModule.useDeleteChatSession);
  const mockOnOpenChange = vi.fn();
  const mockDepartureCommand = vi.fn();
  const mockMutate = vi.fn();
  const createMutationResult = (
    overrides: { isPending?: boolean } = {},
  ): ReturnType<typeof useChatSessionQueriesModule.useDeleteChatSession> => {
    const result = {
      context: undefined,
      data: undefined,
      error: null,
      failureCount: 0,
      failureReason: null,
      isError: false,
      isIdle: true,
      isPaused: false,
      mutate: mockMutate,
      mutateAsync: vi.fn(),
      isPending: false,
      isSuccess: false,
      reset: vi.fn(),
      status: "idle",
      submittedAt: 0,
      variables: undefined,
    } satisfies ReturnType<typeof useChatSessionQueriesModule.useDeleteChatSession>;
    if (!overrides.isPending) return result;
    return {
      ...result,
      isIdle: false,
      isPending: true,
      status: "pending",
      variables: buildSessionId("test-session-id"),
    } satisfies ReturnType<typeof useChatSessionQueriesModule.useDeleteChatSession>;
  };

  const defaultProps = {
    open: true,
    onOpenChange: mockOnOpenChange,
    sessionId: buildSessionId("test-session-id"),
    departureCommand: mockDepartureCommand,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseDeleteChatSession.mockReturnValue(createMutationResult());
  });

  it("renders dialog with title and description", () => {
    render(<DeleteSessionDialog {...defaultProps} />);

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(screen.getByText("Delete Chat Session")).toBeInTheDocument();
    expect(screen.getByText(/Are you sure you want to delete this chat session/)).toBeInTheDocument();
  });

  it("calls onOpenChange when cancel button is clicked", async () => {
    const user = userEvent.setup();
    render(<DeleteSessionDialog {...defaultProps} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    await user.click(cancelButton);

    expect(mockOnOpenChange).toHaveBeenCalledWith(false);
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("calls mutate when confirm button is clicked", async () => {
    const user = userEvent.setup();
    render(<DeleteSessionDialog {...defaultProps} />);

    const confirmButton = screen.getByRole("button", { name: "Delete" });
    await user.click(confirmButton);

    expect(mockMutate).toHaveBeenCalledWith(buildSessionId("test-session-id"), expect.any(Object));
  });

  it("calls onSuccess and shows success toast after successful deletion", async () => {
    const user = userEvent.setup();
    mockMutate.mockImplementation((_sessionId, options) => {
      options?.onSuccess?.();
    });

    render(<DeleteSessionDialog {...defaultProps} />);

    const confirmButton = screen.getByRole("button", { name: "Delete" });
    await user.click(confirmButton);

    await waitFor(() => {
      expect(mockHandleSuccess).toHaveBeenCalledWith("Chat session deleted successfully");
      expect(mockOnOpenChange).toHaveBeenCalledWith(false);
      expect(mockDepartureCommand).toHaveBeenCalledWith(buildSessionId("test-session-id"), "session-gone");
    });
  });

  it("disables buttons when mutation is pending", () => {
    mockUseDeleteChatSession.mockReturnValue(createMutationResult({ isPending: true }));

    render(<DeleteSessionDialog {...defaultProps} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const confirmButton = screen.getByRole("button", { name: "Deleting..." });

    expect(cancelButton).toBeDisabled();
    expect(confirmButton).toBeDisabled();
  });

  it("disables confirmation and explains canonical recovery without blocking Cancel", () => {
    render(
      <DeleteSessionDialog
        {...defaultProps}
        persistedMutationUnavailableReason="Review the newer chat update before changing this chat."
      />,
    );

    expect(screen.getByText("Review the newer chat update before changing this chat.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeEnabled();
  });

  it("does not start deletion or close while confirmation is blocked by canonical recovery", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<DeleteSessionDialog {...defaultProps} />);

    expect(screen.getByRole("button", { name: "Delete" })).toBeEnabled();

    rerender(
      <DeleteSessionDialog
        {...defaultProps}
        persistedMutationUnavailableReason="Review the newer chat update before changing this chat."
      />,
    );

    await user.click(screen.getByRole("button", { name: "Delete" }));

    expect(mockMutate).not.toHaveBeenCalled();
    expect(mockDepartureCommand).not.toHaveBeenCalled();
    expect(mockOnOpenChange).not.toHaveBeenCalled();
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
  });

  it("shows deleting state text when mutation is pending", () => {
    mockUseDeleteChatSession.mockReturnValue(createMutationResult({ isPending: true }));

    render(<DeleteSessionDialog {...defaultProps} />);

    expect(screen.getByText("Deleting...")).toBeInTheDocument();
    expect(screen.queryByText("Delete")).not.toBeInTheDocument();
  });

  it("returns null when sessionId is null", () => {
    const { container } = render(<DeleteSessionDialog {...defaultProps} sessionId={null} />);

    expect(container.firstChild).toBeNull();
  });

  it("does not call mutate when sessionId is null", () => {
    render(<DeleteSessionDialog {...defaultProps} sessionId={null} />);

    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("does not render dialog when open is false", () => {
    render(<DeleteSessionDialog {...defaultProps} open={false} />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

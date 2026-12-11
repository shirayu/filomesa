import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useUsersModule from "@/hooks/api/useUsers";
import * as useAuthModule from "@/hooks/auth/useAuth";
import { createMockUseAuth } from "@/test/mocks/auth";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, render } from "@/test/utils/test-utils";
import type { HttpValidationError, UserResponse } from "@/types/api/types.gen";
import type { UserId } from "@/types/semantic-types.gen";
import { DeleteUserDialog } from "./DeleteUserDialog";

vi.mock("@/hooks/api/useUsers", () => ({
  useDeleteUser: vi.fn(),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: vi.fn(),
}));

describe("DeleteUserDialog", () => {
  const mockUseDeleteUser = vi.mocked(useUsersModule.useDeleteUser);
  const mockUseAuth = vi.mocked(useAuthModule.useAuth);
  const mockOnOpenChange = vi.fn();
  const mockOnSuccess = vi.fn();
  const mockMutate = vi.fn();
  const createMutationResult = (overrides: { isPending?: boolean } = {}) =>
    createMockMutationResult<void, HttpValidationError, UserId>({ mutate: mockMutate, isPending: false, ...overrides });

  const testUser: UserResponse = {
    id: buildUserId("user-123"),
    username: "testuser",
    email: "test@example.com",
    role: "user",
    is_active: true,
  };

  const currentUser: UserResponse = {
    id: buildUserId("current-user-456"),
    username: "currentuser",
    email: "current@example.com",
    role: "admin",
    is_active: true,
  };

  const defaultProps = {
    open: true,
    onOpenChange: mockOnOpenChange,
    user: testUser,
    onSuccess: mockOnSuccess,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseDeleteUser.mockReturnValue(createMutationResult());
    mockUseAuth.mockReturnValue(createMockUseAuth({ user: currentUser }));
  });

  it("renders dialog with title and description", () => {
    render(<DeleteUserDialog {...defaultProps} />);

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(screen.getByText("Delete User")).toBeInTheDocument();
  });

  it("shows confirmation message with username", () => {
    render(<DeleteUserDialog {...defaultProps} />);

    expect(screen.getByText(/Are you sure you want to delete user "testuser"/)).toBeInTheDocument();
  });

  it("calls onOpenChange when cancel button is clicked", async () => {
    const user = userEvent.setup();
    render(<DeleteUserDialog {...defaultProps} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    await user.click(cancelButton);

    expect(mockOnOpenChange).toHaveBeenCalledWith(false);
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("calls mutate when delete button is clicked", async () => {
    const user = userEvent.setup();
    render(<DeleteUserDialog {...defaultProps} />);

    const deleteButton = screen.getByRole("button", { name: "Delete" });
    await user.click(deleteButton);

    expect(mockMutate).toHaveBeenCalledWith(buildUserId("user-123"), expect.any(Object));
  });

  it("calls onSuccess after successful deletion", async () => {
    const user = userEvent.setup();
    mockMutate.mockImplementation((_userId, options) => {
      options?.onSuccess?.();
    });

    render(<DeleteUserDialog {...defaultProps} />);

    const deleteButton = screen.getByRole("button", { name: "Delete" });
    await user.click(deleteButton);

    await waitFor(() => {
      expect(mockOnSuccess).toHaveBeenCalledTimes(1);
    });
  });

  it("prevents self-deletion and shows warning message", () => {
    mockUseAuth.mockReturnValue(createMockUseAuth({ user: testUser }));

    render(<DeleteUserDialog {...defaultProps} />);

    expect(screen.getByText("You cannot delete your own account.")).toBeInTheDocument();
    const deleteButton = screen.getByRole("button", { name: "Delete" });
    expect(deleteButton).toBeDisabled();
  });

  it("does not call mutate when trying to delete self", async () => {
    const user = userEvent.setup();
    mockUseAuth.mockReturnValue(createMockUseAuth({ user: testUser }));

    render(<DeleteUserDialog {...defaultProps} />);

    const deleteButton = screen.getByRole("button", { name: "Delete" });
    expect(deleteButton).toBeDisabled();

    // Even if somehow clicked, should not mutate
    await user.click(deleteButton);
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("disables buttons when mutation is pending", () => {
    mockUseDeleteUser.mockReturnValue(createMutationResult({ isPending: true }));

    render(<DeleteUserDialog {...defaultProps} />);

    const cancelButton = screen.getByRole("button", { name: "Cancel" });
    const deleteButton = screen.getByRole("button", { name: "Deleting..." });

    expect(cancelButton).toBeDisabled();
    expect(deleteButton).toBeDisabled();
  });

  it("shows deleting state text when mutation is pending", () => {
    mockUseDeleteUser.mockReturnValue(createMutationResult({ isPending: true }));

    render(<DeleteUserDialog {...defaultProps} />);

    expect(screen.getByText("Deleting...")).toBeInTheDocument();
    expect(screen.queryByText("Delete")).not.toBeInTheDocument();
  });

  it("does not call mutate when user.id is empty", async () => {
    const user = userEvent.setup();
    const userWithoutId = { ...testUser, id: null };

    render(<DeleteUserDialog {...defaultProps} user={userWithoutId} />);

    const deleteButton = screen.getByRole("button", { name: "Delete" });
    await user.click(deleteButton);

    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("does not render dialog when open is false", () => {
    render(<DeleteUserDialog {...defaultProps} open={false} />);

    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });
});

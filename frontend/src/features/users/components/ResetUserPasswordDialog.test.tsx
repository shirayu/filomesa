import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useUsersModule from "@/hooks/api/useUsers";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, render } from "@/test/utils/test-utils";
import type { HttpValidationError, UserResponse } from "@/types/api/types.gen";
import type { UserId } from "@/types/semantic-types.gen";
import { ResetUserPasswordDialog } from "./ResetUserPasswordDialog";

vi.mock("@/hooks/api/useUsers", () => ({
  useResetUserPassword: vi.fn(),
}));

describe("ResetUserPasswordDialog", () => {
  const mockUseResetUserPassword = vi.mocked(useUsersModule.useResetUserPassword);
  const mutate = vi.fn();
  const onOpenChange = vi.fn();
  const onSuccess = vi.fn();
  const user: UserResponse = {
    id: buildUserId("user-123"),
    username: "testuser",
    email: "test@example.com",
    role: "user",
    is_active: true,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseResetUserPassword.mockReturnValue(
      createMockMutationResult<void, HttpValidationError, { id: UserId; password: string }>({
        mutate,
        isPending: false,
      }),
    );
  });

  it("shows password requirements and confirmation field", () => {
    render(<ResetUserPasswordDialog open onOpenChange={onOpenChange} user={user} onSuccess={onSuccess} />);

    expect(screen.getByText("Password requirements")).toBeInTheDocument();
    expect(screen.getByText("8 to 128 characters")).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Confirm new password/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reset password" })).toBeDisabled();
  });

  it("keeps submission disabled for invalid or mismatched passwords", async () => {
    const userEventInstance = userEvent.setup();
    render(<ResetUserPasswordDialog open onOpenChange={onOpenChange} user={user} onSuccess={onSuccess} />);

    const passwordInput = screen.getByLabelText(/^Password/);
    const confirmationInput = screen.getByLabelText(/^Confirm new password/);
    await userEventInstance.type(passwordInput, "Aa1!aaaa");
    await userEventInstance.type(confirmationInput, "Aa1!aaab");

    expect(screen.getByRole("button", { name: "Reset password" })).toBeDisabled();
    expect(await screen.findByText("Passwords do not match")).toBeInTheDocument();
    expect(mutate).not.toHaveBeenCalled();
  });

  it("submits only the target user id and password and calls success callback", async () => {
    const userEventInstance = userEvent.setup();
    mutate.mockImplementation((_payload, options) => options?.onSuccess?.());
    render(<ResetUserPasswordDialog open onOpenChange={onOpenChange} user={user} onSuccess={onSuccess} />);

    const passwordInput = screen.getByLabelText(/^Password/);
    const confirmationInput = screen.getByLabelText(/^Confirm new password/);
    await userEventInstance.type(passwordInput, "Aa1!aaaa");
    await userEventInstance.type(confirmationInput, "Aa1!aaaa");
    await userEventInstance.click(screen.getByRole("button", { name: "Reset password" }));

    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith({ id: user.id, password: "Aa1!aaaa" }, expect.any(Object));
    });
    expect(mutate.mock.calls[0][0]).not.toHaveProperty("confirm_password");
    expect(onSuccess).toHaveBeenCalledOnce();
  });

  it("disables submission while reset is pending", () => {
    mockUseResetUserPassword.mockReturnValue(
      createMockMutationResult<void, HttpValidationError, { id: UserId; password: string }>({
        mutate,
        isPending: true,
      }),
    );
    render(<ResetUserPasswordDialog open onOpenChange={onOpenChange} user={user} onSuccess={onSuccess} />);

    expect(screen.getByRole("button", { name: "Resetting..." })).toBeDisabled();
  });
});

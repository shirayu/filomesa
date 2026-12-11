import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import type { UserResponse } from "@/types/api/types.gen";
import { ResetUserPasswordDialog } from "./ResetUserPasswordDialog";

const mocks = vi.hoisted(() => ({
  resetUserPassword: vi.fn(),
}));

vi.mock("@/types/api/sdk.gen", async () => {
  const actual = await vi.importActual<typeof import("@/types/api/sdk.gen")>("@/types/api/sdk.gen");
  return {
    ...actual,
    resetUserPasswordApiAdminUsersUserIdPasswordPut: (...args: unknown[]) => mocks.resetUserPassword(...args),
  };
});

describe("ResetUserPasswordDialog auth recovery", () => {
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
  });

  it("keeps the dialog open and does not call success after the disabled mutation rejects", async () => {
    const businessError = { error_code: "error.auth.invalidCredentials", category: "auth" };
    mocks.resetUserPassword.mockRejectedValue(businessError);
    const userEventInstance = userEvent.setup();
    render(<ResetUserPasswordDialog open onOpenChange={onOpenChange} user={user} onSuccess={onSuccess} />);

    await userEventInstance.type(screen.getByLabelText(/^Password/), "Aa1!aaaa");
    await userEventInstance.type(screen.getByLabelText(/^Confirm new password/), "Aa1!aaaa");
    await userEventInstance.click(screen.getByRole("button", { name: "Reset password" }));

    await waitFor(() => expect(mocks.resetUserPassword).toHaveBeenCalledOnce());
    expect(onSuccess).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });
});

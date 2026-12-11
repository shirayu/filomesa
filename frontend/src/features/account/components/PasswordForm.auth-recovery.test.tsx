import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { PasswordForm } from "./PasswordForm";

const mocks = vi.hoisted(() => ({
  changePassword: vi.fn(),
  completeLocalLogout: vi.fn(),
}));

vi.mock("@/types/api/sdk.gen", async () => {
  const actual = await vi.importActual<typeof import("@/types/api/sdk.gen")>("@/types/api/sdk.gen");
  return {
    ...actual,
    changePasswordApiUsersMePasswordPut: (...args: unknown[]) => mocks.changePassword(...args),
  };
});

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({ completeLocalLogout: mocks.completeLocalLogout }),
}));

describe("PasswordForm auth recovery", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("does not sign out after the disabled mutation rejects with a business auth error", async () => {
    const businessError = { error_code: "error.auth.invalidCredentials", category: "auth" };
    mocks.changePassword.mockRejectedValue(businessError);
    const userEventInstance = userEvent.setup();
    render(<PasswordForm />);

    await userEventInstance.type(screen.getByLabelText(/Current password/), "WrongPassword1!");
    await userEventInstance.type(screen.getByLabelText(/New password/), "Aa1!aaaa");
    await userEventInstance.type(screen.getByLabelText(/Confirm new password/), "Aa1!aaaa");
    await userEventInstance.click(screen.getByRole("button", { name: "Change password" }));

    await waitFor(() => expect(mocks.changePassword).toHaveBeenCalledOnce());
    expect(mocks.completeLocalLogout).not.toHaveBeenCalled();
  });
});

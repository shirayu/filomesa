import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { PasswordForm } from "./PasswordForm";
import { ProfileForm } from "./ProfileForm";

const mocks = vi.hoisted(() => ({
  updateMe: vi.fn(),
  changePassword: vi.fn(),
  completeLocalLogout: vi.fn(),
}));

vi.mock("react-i18next", () => ({
  useTranslation: () => ({ t: (key: string) => key }),
}));

vi.mock("@/hooks/api/useAccount", () => ({
  useUpdateMe: () => ({
    mutate: mocks.updateMe,
    mutateAsync: async (payload: { username: string; email?: string | null }) => {
      mocks.updateMe(payload);
      return { ...user, ...payload };
    },
    isPending: false,
  }),
  useChangePassword: () => ({ mutate: mocks.changePassword, isPending: false }),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({ completeLocalLogout: mocks.completeLocalLogout }),
}));

const user = {
  id: buildUserId("user-1"),
  username: "test-user",
  email: "test@example.com",
  role: "user" as const,
  is_active: true,
};

describe("account forms", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("submits an empty profile email as null without changing the generated field contract", async () => {
    const userEventInstance = userEvent.setup();
    render(<ProfileForm user={user} />);

    await userEventInstance.clear(screen.getByLabelText("common.labels.email"));
    await userEventInstance.click(screen.getByRole("button", { name: "userSettings.account.actions.saveProfile" }));

    await waitFor(() => {
      expect(mocks.updateMe).toHaveBeenCalledWith({ username: "test-user", email: null });
    });
  });

  it("renders a null profile email as an empty controlled input", () => {
    const consoleError = vi.spyOn(console, "error").mockImplementation(() => {});

    try {
      render(<ProfileForm user={{ ...user, email: null }} />);

      expect(screen.getByLabelText("common.labels.email")).toHaveValue("");
      expect(consoleError).not.toHaveBeenCalled();
    } finally {
      consoleError.mockRestore();
    }
  });

  it("keeps the edited username while applying a refreshed email", () => {
    const view = render(<ProfileForm user={user} />);
    fireEvent.change(screen.getByRole("textbox", { name: /common\.labels\.username/ }), {
      target: { value: "draft-name" },
    });

    view.rerender(<ProfileForm user={{ ...user, email: "refreshed@example.com" }} />);

    expect(screen.getByRole("textbox", { name: /common\.labels\.username/ })).toHaveValue("draft-name");
    expect(screen.getByLabelText("common.labels.email")).toHaveValue("refreshed@example.com");
  });

  it("shows password requirements before input and rejects mismatched confirmation", async () => {
    const userEventInstance = userEvent.setup();
    render(<PasswordForm />);

    expect(screen.getByText("userSettings.account.password.apiKeysInvalidated")).toBeInTheDocument();
    expect(screen.getByText("auth.passwordRequirements.length")).toBeInTheDocument();
    expect(screen.getByText("auth.passwordRequirements.length").closest("li")).toHaveAttribute("data-valid", "false");

    await userEventInstance.type(screen.getByLabelText(/account\.fields\.currentPassword/), "OldPassword1!");
    await userEventInstance.type(screen.getByLabelText(/account\.fields\.newPassword/), "Aa1!aaaa");
    await userEventInstance.type(screen.getByLabelText(/account\.fields\.confirmPassword/), "Aa1!aaab");
    await userEventInstance.click(screen.getByRole("button", { name: "userSettings.account.actions.changePassword" }));

    expect(await screen.findByText("Passwords do not match")).toBeInTheDocument();
    expect(mocks.changePassword).not.toHaveBeenCalled();
  });

  it("sends only the generated password fields and signs out after success", async () => {
    const userEventInstance = userEvent.setup();
    render(<PasswordForm />);

    await userEventInstance.type(screen.getByLabelText(/account\.fields\.currentPassword/), "OldPassword1!");
    await userEventInstance.type(screen.getByLabelText(/account\.fields\.newPassword/), "Aa1!aaaa");
    await userEventInstance.type(screen.getByLabelText(/account\.fields\.confirmPassword/), "Aa1!aaaa");
    await userEventInstance.click(screen.getByRole("button", { name: "userSettings.account.actions.changePassword" }));

    await waitFor(() => expect(mocks.changePassword).toHaveBeenCalledOnce());
    const [payload, options] = mocks.changePassword.mock.calls[0];
    expect(payload).toEqual({ current_password: "OldPassword1!", new_password: "Aa1!aaaa" });
    expect(payload).not.toHaveProperty("confirm_password");

    options.onSuccess();
    expect(mocks.completeLocalLogout).toHaveBeenCalledOnce();
  });
});

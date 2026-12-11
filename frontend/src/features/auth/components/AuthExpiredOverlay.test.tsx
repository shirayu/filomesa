import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render } from "@/test/utils/test-utils";
import { AuthExpiredOverlay } from "./AuthExpiredOverlay";

describe("AuthExpiredOverlay", () => {
  const login = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("submits credentials without redirecting away from the current page", async () => {
    const user = userEvent.setup();

    render(<AuthExpiredOverlay isLoggingIn={false} login={login} loginError={null} />);

    await user.type(screen.getByLabelText("Username"), "alice");
    await user.type(screen.getByLabelText("Password"), "secret");
    await user.click(await screen.findByRole("button", { name: "Login and continue" }));

    expect(login).toHaveBeenCalledWith(
      {
        username: "alice",
        password: "secret",
      },
      { redirect: false },
    );
  });

  it("disables submit while logging in", () => {
    render(<AuthExpiredOverlay isLoggingIn login={login} loginError={null} />);

    expect(screen.getByRole("button", { name: "Logging in..." })).toBeDisabled();
  });

  it("renders API login errors inside the dialog", () => {
    const loginError = { code: "error.auth.invalidCredentials" as const };

    render(<AuthExpiredOverlay isLoggingIn={false} login={login} loginError={loginError} />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("Invalid username or password");
    expect(screen.getByRole("alert")).not.toHaveTextContent("validation-secret");
    expect(screen.getByRole("alert")).not.toHaveTextContent("error.auth.invalidCredentials");
  });

  it("renders a safe client failure translation without the raw exception", () => {
    render(
      <AuthExpiredOverlay isLoggingIn={false} login={login} loginError={{ code: "error.client.auth.loginNetwork" }} />,
    );

    expect(screen.getByRole("alert")).toHaveTextContent("Unable to connect. Check your connection and try again.");
    expect(screen.getByRole("alert")).not.toHaveTextContent("Failed to fetch");
  });

  it("renders a non-modal dialog surface with a pointer-through backdrop", () => {
    const { container } = render(<AuthExpiredOverlay isLoggingIn={false} login={login} loginError={null} />);

    const dialog = screen.getByRole("dialog");
    expect(dialog).not.toHaveAttribute("aria-modal");
    expect(dialog).toHaveAttribute("aria-labelledby", "auth-expired-dialog-title");
    expect(dialog.className).toContain("pointer-events-auto");

    const root = container.firstElementChild;
    expect(root).not.toBeNull();
    expect(root?.className).toContain("pointer-events-none");
  });
});

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render as rtlRender, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { I18nextProvider } from "react-i18next";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useAuthModule from "@/hooks/auth/useAuth";
import i18n from "@/lib/i18n";
import { createMockUseAuth } from "@/test/mocks/auth";
import { render } from "@/test/utils/test-utils";
import { LoginForm } from "./LoginForm";

const renderWithLocationState = (state: unknown) => {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return rtlRender(
    <I18nextProvider i18n={i18n}>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[{ pathname: "/login", state }]}>
          <LoginForm />
        </MemoryRouter>
      </QueryClientProvider>
    </I18nextProvider>,
  );
};

// Mock useAuth hook
vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: vi.fn(),
}));

describe("LoginForm", () => {
  const mockLogin = vi.fn();
  const mockUseAuth = vi.mocked(useAuthModule.useAuth);

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAuth.mockReturnValue(createMockUseAuth({ login: mockLogin }));
  });

  it("does not display anything when no error message", () => {
    render(<LoginForm />);

    expect(screen.queryByText("Login failed")).not.toBeInTheDocument();
  });

  it("displays error message when loginError exists", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        login: mockLogin,
        loginError: { code: "error.auth.invalidCredentials" },
      }),
    );

    render(<LoginForm />);

    expect(screen.getByText("Invalid username or password")).toBeInTheDocument();
  });

  it("displays only the translated backend code without diagnostic fields", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        login: mockLogin,
        loginError: { code: "error.auth.invalidCredentials" },
      }),
    );

    render(<LoginForm />);

    expect(screen.getByText("Invalid username or password")).toBeInTheDocument();
    expect(screen.queryByText("backend-secret-detail")).not.toBeInTheDocument();
    expect(screen.queryByText("error.auth.invalidCredentials")).not.toBeInTheDocument();
  });

  it("displays the safe translation for a client timeout code", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        login: mockLogin,
        loginError: { code: "error.client.auth.loginTimeout" },
      }),
    );

    render(<LoginForm />);

    expect(screen.getByText("Login timed out. Please try again.")).toBeInTheDocument();
  });

  it("calls login function when form is submitted", async () => {
    const user = userEvent.setup();

    render(<LoginForm />);

    await user.type(screen.getByLabelText("Username"), "testuser");
    await user.type(screen.getByLabelText("Password"), "testpass");
    await user.click(await screen.findByRole("button", { name: /login/i }));

    expect(mockLogin).toHaveBeenCalledWith(
      {
        username: "testuser",
        password: "testpass",
      },
      { redirectTo: undefined },
    );
  });

  it("passes redirectTo built from location.state.from including query and hash", async () => {
    const user = userEvent.setup();

    renderWithLocationState({ from: { pathname: "/protected", search: "?tab=x", hash: "#section" } });

    await user.type(screen.getByLabelText("Username"), "testuser");
    await user.type(screen.getByLabelText("Password"), "testpass");
    await user.click(await screen.findByRole("button", { name: /login/i }));

    expect(mockLogin).toHaveBeenCalledWith(
      { username: "testuser", password: "testpass" },
      { redirectTo: "/protected?tab=x#section" },
    );
  });

  it.each([
    ["missing state", undefined],
    ["malformed state", { from: "not-an-object" }],
  ])("omits redirectTo when location.state is %s", async (_label, state) => {
    const user = userEvent.setup();

    renderWithLocationState(state);

    await user.type(screen.getByLabelText("Username"), "testuser");
    await user.type(screen.getByLabelText("Password"), "testpass");
    await user.click(await screen.findByRole("button", { name: /login/i }));

    expect(mockLogin).toHaveBeenCalledWith({ username: "testuser", password: "testpass" }, { redirectTo: undefined });
  });

  it("disables button while logging in", () => {
    mockUseAuth.mockReturnValue(
      createMockUseAuth({
        login: mockLogin,
        isLoggingIn: true,
      }),
    );

    render(<LoginForm />);

    expect(screen.getByRole("button")).toBeDisabled();
    expect(screen.getByText("Logging in...")).toBeInTheDocument();
  });
});

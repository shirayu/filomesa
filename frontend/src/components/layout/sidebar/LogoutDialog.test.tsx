import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildAuthSessionId } from "@/test/utils/semantic-type-builders";
import { render, screen } from "@/test/utils/test-utils";
import type { AuthSessionsResponse } from "@/types/api/types.gen";
import { LogoutButton } from "./LogoutDialog";

const logoutMock = vi.fn();
const logoutAllDevicesMock = vi.fn();

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({
    logout: logoutMock,
    logoutAllDevices: logoutAllDevicesMock,
    isLoggingOutAllDevices: false,
  }),
}));

interface SessionsQueryState {
  data: AuthSessionsResponse | undefined;
  isLoading: boolean;
  isError: boolean;
}

const sessionsQueryState = vi.hoisted(
  (): SessionsQueryState => ({
    data: undefined,
    isLoading: false,
    isError: false,
  }),
);

vi.mock("@/hooks/api/useAuthSessions", () => ({
  useAuthSessions: () => sessionsQueryState,
}));

const buildSessions = (otherCount: number): AuthSessionsResponse => ({
  sessions: [
    {
      auth_session_id: buildAuthSessionId("current-session"),
      created_at: "2024-01-01T00:00:00Z",
      last_seen_at: "2024-01-02T00:00:00Z",
      expires_at: new Date(Date.now() + 3600 * 1000).toISOString(),
      is_current: true,
      device_label: null,
    },
    ...Array.from({ length: otherCount }, (_, index) => ({
      auth_session_id: buildAuthSessionId(`other-session-${index}`),
      created_at: "2024-01-01T00:00:00Z",
      last_seen_at: null,
      expires_at: new Date(Date.now() + 3600 * 1000).toISOString(),
      is_current: false,
      device_label: null,
    })),
  ],
});

describe("LogoutButton", () => {
  beforeEach(() => {
    logoutMock.mockClear();
    logoutAllDevicesMock.mockClear();
    sessionsQueryState.data = undefined;
    sessionsQueryState.isLoading = false;
    sessionsQueryState.isError = false;
  });

  it("opens dialog and triggers logout on confirmation", async () => {
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));
    expect(screen.getByText("Confirm Logout")).toBeInTheDocument();

    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));
    expect(logoutMock).toHaveBeenCalled();
  });

  it("can cancel logout", async () => {
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByText("Confirm Logout")).not.toBeInTheDocument();
  });

  it("shows the remaining session count when known and non-zero", async () => {
    sessionsQueryState.data = buildSessions(2);
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));

    expect(screen.getByText("You have 2 other sessions that are still active.")).toBeInTheDocument();
  });

  it("falls back to the plain message when the count is unknown (loading)", async () => {
    sessionsQueryState.isLoading = true;
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));

    expect(screen.getByText("Are you sure you want to logout?")).toBeInTheDocument();
  });

  it("falls back to the plain message when the count fetch failed", async () => {
    sessionsQueryState.isError = true;
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));

    expect(screen.getByText("Are you sure you want to logout?")).toBeInTheDocument();
  });

  it("does not offer the all-devices logout action when there are no other active sessions", async () => {
    sessionsQueryState.data = buildSessions(0);
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));

    expect(screen.queryByRole("button", { name: "Log out all devices instead" })).not.toBeInTheDocument();
  });

  it("does not offer the all-devices logout action while the session count is loading", async () => {
    sessionsQueryState.isLoading = true;
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));

    expect(screen.queryByRole("button", { name: "Log out all devices instead" })).not.toBeInTheDocument();
  });

  it("does not offer the all-devices logout action when the session count fetch failed", async () => {
    sessionsQueryState.isError = true;
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));

    expect(screen.queryByRole("button", { name: "Log out all devices instead" })).not.toBeInTheDocument();
  });

  it("offers a distinct two-step confirmation for all-devices logout when other sessions exist", async () => {
    sessionsQueryState.data = buildSessions(3);
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));
    await user.click(screen.getByRole("button", { name: "Log out all devices instead" }));

    // The normal logout dialog is replaced by the dedicated destructive dialog.
    expect(screen.queryByText("Confirm Logout")).not.toBeInTheDocument();
    expect(screen.getByText("Log out all devices?")).toBeInTheDocument();
    expect(
      screen.getByText(
        "This will end every session, including this device, right now. You and anyone signed in on 3 other devices will need to sign in again.",
      ),
    ).toBeInTheDocument();

    expect(logoutAllDevicesMock).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "End all sessions" }));
    expect(logoutAllDevicesMock).toHaveBeenCalled();
    expect(logoutMock).not.toHaveBeenCalled();
  });

  it("can cancel the all-devices logout confirmation without logging out", async () => {
    sessionsQueryState.data = buildSessions(1);
    const user = userEvent.setup();
    render(<LogoutButton />);

    await user.click(screen.getByRole("button", { name: "Logout" }));
    await user.click(screen.getByRole("button", { name: "Log out all devices instead" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByText("Log out all devices?")).not.toBeInTheDocument();
    expect(logoutAllDevicesMock).not.toHaveBeenCalled();
    expect(logoutMock).not.toHaveBeenCalled();
  });
});

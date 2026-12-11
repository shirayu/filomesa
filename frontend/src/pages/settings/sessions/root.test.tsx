import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useAuthSessions, useRevokeAuthSession } from "@/hooks/api/useAuthSessions";
import { useAuth } from "@/hooks/auth/useAuth";
import { createMockUseAuth } from "@/test/mocks/auth";
import { buildAuthSessionId } from "@/test/utils/semantic-type-builders";
import {
  createMockMutationResult,
  createMockQueryError,
  createMockQueryLoading,
  createMockQuerySuccess,
  render,
} from "@/test/utils/test-utils";
import type { AuthSessionsResponse, HttpValidationError } from "@/types/api/types.gen";
import { SettingsSessionsPage } from "./root";

vi.mock("@/hooks/api/useAuthSessions", () => ({
  useAuthSessions: vi.fn(),
  useRevokeAuthSession: vi.fn(),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/hooks/usePageTitle", () => ({
  usePageTitle: vi.fn(),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({ formatDisplay: (value: string) => `formatted:${value}` }),
}));

const logoutAllDevices = vi.fn();
const revokeMutate = vi.fn();

const sessionCurrent = buildAuthSessionId("session-current");
const sessionOtherWithLastSeen = buildAuthSessionId("session-other-with-lastseen");
const sessionOtherNoLastSeen = buildAuthSessionId("session-other-no-lastseen");

// Independently-authored fixture: mirrors the generated AuthSessionResponse
// shape and the backend ordering contract (last_seen_at desc nulls last, then
// created_at desc nulls last, then id asc), not derived from the component logic.
const buildSessionsResponse = (): AuthSessionsResponse => ({
  sessions: [
    {
      auth_session_id: sessionCurrent,
      created_at: "2024-01-01T00:00:00Z",
      last_seen_at: "2024-01-05T00:00:00Z",
      expires_at: new Date(Date.now() + 3600 * 1000).toISOString(),
      is_current: true,
      device_label: null,
    },
    {
      auth_session_id: sessionOtherWithLastSeen,
      created_at: "2024-01-02T00:00:00Z",
      last_seen_at: "2024-01-03T00:00:00Z",
      expires_at: new Date(Date.now() + 7200 * 1000).toISOString(),
      is_current: false,
      device_label: null,
    },
    {
      auth_session_id: sessionOtherNoLastSeen,
      created_at: null,
      last_seen_at: null,
      expires_at: new Date(Date.now() + 10800 * 1000).toISOString(),
      is_current: false,
      device_label: null,
    },
  ],
});

describe("SettingsSessionsPage", () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useAuth).mockReturnValue(createMockUseAuth({ logoutAllDevices, isLoggingOutAllDevices: false }));
    vi.mocked(useRevokeAuthSession).mockReturnValue(
      createMockMutationResult({ mutate: revokeMutate, isPending: false, isError: false }),
    );
  });

  it("shows a loading state while the session list is loading", () => {
    vi.mocked(useAuthSessions).mockReturnValue(createMockQueryLoading<AuthSessionsResponse, HttpValidationError>());

    render(<SettingsSessionsPage />);

    expect(screen.getByText("Loading...")).toBeInTheDocument();
  });

  it("shows an error state when the session list fails to load", () => {
    const error: HttpValidationError = { detail: [] };
    vi.mocked(useAuthSessions).mockReturnValue(createMockQueryError<AuthSessionsResponse, HttpValidationError>(error));

    render(<SettingsSessionsPage />);

    expect(screen.getByText("Could not load your sessions")).toBeInTheDocument();
  });

  it("shows an empty state when there are no sessions", () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>({ sessions: [] }),
    );

    render(<SettingsSessionsPage />);

    expect(screen.getByTestId("sessions-empty-state")).toHaveTextContent("No active sessions found.");
  });

  it("marks the current session and disables its revoke button", () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>(buildSessionsResponse()),
    );

    render(<SettingsSessionsPage />);

    const rows = screen.getAllByTestId("session-row");
    expect(rows[0]).toHaveTextContent(sessionCurrent);
    expect(screen.getByTestId("session-current-badge")).toBeInTheDocument();

    const revokeButtons = screen.getAllByTestId("session-revoke-button");
    expect(revokeButtons[0]).toBeDisabled();
    expect(revokeButtons[1]).not.toBeDisabled();
  });

  it("shows the unavailable label for null created_at/last_seen_at", () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>(buildSessionsResponse()),
    );

    render(<SettingsSessionsPage />);

    expect(screen.getAllByText("Unavailable").length).toBeGreaterThan(0);
  });

  it("shows the device label and a fallback when device information is unavailable", () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>({
        sessions: [
          {
            auth_session_id: sessionCurrent,
            created_at: "2024-01-01T00:00:00Z",
            last_seen_at: "2024-01-05T00:00:00Z",
            expires_at: new Date(Date.now() + 3600 * 1000).toISOString(),
            is_current: true,
            device_label: "Chrome on Windows",
          },
          {
            auth_session_id: sessionOtherNoLastSeen,
            created_at: null,
            last_seen_at: null,
            expires_at: new Date(Date.now() + 7200 * 1000).toISOString(),
            is_current: false,
            device_label: null,
          },
        ],
      }),
    );

    render(<SettingsSessionsPage />);

    const deviceLabels = screen.getAllByTestId("session-device-label");
    expect(deviceLabels[0]).toHaveTextContent("Chrome on Windows");
    expect(deviceLabels[1]).toHaveTextContent("Device unavailable");
  });

  it("shows relative time for each session timestamp", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2024-01-05T00:00:10Z"));
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>({
        sessions: [
          {
            auth_session_id: sessionCurrent,
            created_at: "2024-01-05T00:00:00Z",
            last_seen_at: "2024-01-05T00:00:05Z",
            expires_at: "2024-01-05T00:00:20Z",
            is_current: true,
            device_label: null,
          },
        ],
      }),
    );

    render(<SettingsSessionsPage />);

    expect(screen.getAllByText(/seconds ago/)).toHaveLength(2);
    expect(screen.getByText(/in 10 seconds/)).toBeInTheDocument();
  });

  it("opens a confirmation dialog and revokes a non-current session", async () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>(buildSessionsResponse()),
    );
    const user = userEvent.setup();

    render(<SettingsSessionsPage />);

    const revokeButtons = screen.getAllByTestId("session-revoke-button");
    await user.click(revokeButtons[1]!);

    expect(screen.getByText("Revoke this session?")).toBeInTheDocument();
    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    expect(revokeMutate).toHaveBeenCalledWith(sessionOtherWithLastSeen, expect.any(Object));
  });

  it("shows a per-row error only for the session whose revoke mutation failed", () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>(buildSessionsResponse()),
    );
    vi.mocked(useRevokeAuthSession).mockReturnValue(
      createMockMutationResult({
        mutate: revokeMutate,
        isPending: false,
        isError: true,
        variables: sessionOtherWithLastSeen,
      }),
    );

    render(<SettingsSessionsPage />);

    const rowErrors = screen.getAllByTestId("session-row-error");
    expect(rowErrors).toHaveLength(1);
  });

  it("does not offer logout-all when there are no other active sessions", () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>({
        sessions: [
          {
            auth_session_id: sessionCurrent,
            created_at: "2024-01-01T00:00:00Z",
            last_seen_at: "2024-01-01T00:00:00Z",
            expires_at: new Date(Date.now() + 3600 * 1000).toISOString(),
            is_current: true,
            device_label: null,
          },
        ],
      }),
    );

    render(<SettingsSessionsPage />);

    expect(screen.queryByTestId("sessions-logout-all-trigger")).not.toBeInTheDocument();
  });

  it("offers logout-all when other active sessions exist and confirms via a distinct dialog", async () => {
    vi.mocked(useAuthSessions).mockReturnValue(
      createMockQuerySuccess<AuthSessionsResponse, HttpValidationError>(buildSessionsResponse()),
    );
    const user = userEvent.setup();

    render(<SettingsSessionsPage />);

    await user.click(screen.getByTestId("sessions-logout-all-trigger"));
    expect(screen.getByText("Log out all devices?")).toBeInTheDocument();

    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));
    expect(logoutAllDevices).toHaveBeenCalledOnce();
  });
});

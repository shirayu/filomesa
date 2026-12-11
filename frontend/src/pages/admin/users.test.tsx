import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import * as useUsersModule from "@/hooks/api/useUsers";
import * as useAuthModule from "@/hooks/auth/useAuth";
import { createMockUseAuth } from "@/test/mocks/auth";
import {
  createMockUseCreateUser,
  createMockUseDeleteUser,
  createMockUseResetUserPassword,
  createMockUseUpdateUser,
  createMockUseUsers,
  mockAdminUser,
  mockUser,
  mockUsersResponse,
} from "@/test/mocks/users";
import { buildUserId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { requireHtmlElement } from "@/test/utils/typed-test-fixtures";
import { parseUserId } from "@/types/semantic-types.gen";
import { copyToClipboard } from "@/utils/clipboard";
import { UsersPage } from "./users";

// Mock the hooks
vi.mock("@/hooks/api/useUsers", () => ({
  useUsers: vi.fn(),
  useCreateUser: vi.fn(),
  useUpdateUser: vi.fn(),
  useDeleteUser: vi.fn(),
  useResetUserPassword: vi.fn(),
}));

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: vi.fn(),
}));

vi.mock("@/utils/clipboard", () => ({
  copyToClipboard: vi.fn(),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({ formatDisplay: (value: string) => `formatted:${value}` }),
}));

describe("UsersPage", () => {
  const mockUseUsers = vi.mocked(useUsersModule.useUsers);
  const mockUseCreateUser = vi.mocked(useUsersModule.useCreateUser);
  const mockUseUpdateUser = vi.mocked(useUsersModule.useUpdateUser);
  const mockUseDeleteUser = vi.mocked(useUsersModule.useDeleteUser);
  const mockUseResetUserPassword = vi.mocked(useUsersModule.useResetUserPassword);
  const mockUseAuth = vi.mocked(useAuthModule.useAuth);

  beforeEach(() => {
    vi.clearAllMocks();
    // Suppress React warnings during tests
    vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.spyOn(console, "error").mockImplementation(() => {});
    mockUseUsers.mockReturnValue(createMockUseUsers());
    mockUseCreateUser.mockReturnValue(createMockUseCreateUser());
    mockUseUpdateUser.mockReturnValue(createMockUseUpdateUser());
    mockUseDeleteUser.mockReturnValue(createMockUseDeleteUser());
    mockUseResetUserPassword.mockReturnValue(createMockUseResetUserPassword());
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockAdminUser }));
  });

  it("renders users list correctly", () => {
    render(<UsersPage />);

    expect(screen.getByRole("heading", { name: "User Management", level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "User Management", level: 2 })).not.toBeInTheDocument();
    expect(screen.getByText("User Management")).toBeInTheDocument();

    // Check usernames
    expect(screen.getByText("testuser")).toBeInTheDocument();
    expect(screen.getAllByText("admin")).toHaveLength(2); // username and role badge
    expect(screen.getByText("inactive")).toBeInTheDocument();

    // Check emails
    expect(screen.getByText("test@example.com")).toBeInTheDocument();
    expect(screen.getByText("admin@example.com")).toBeInTheDocument();
    expect(screen.getByText("inactive@example.com")).toBeInTheDocument();
  });

  it("shows a single-line short user ID and copies the full ID", async () => {
    const user = userEvent.setup();
    mockUseUsers.mockReturnValue(
      createMockUseUsers({
        data: {
          ...mockUsersResponse,
          users: [{ ...mockUser, id: parseUserId("0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d") }],
        },
      }),
    );

    render(<UsersPage />);

    const copyButton = screen.getByRole("button", {
      name: "Copy user ID 0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
    });
    expect(copyButton).toHaveTextContent("0a1b2c3d…");
    expect(copyButton).toHaveAttribute("title", "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d");
    expect(copyButton.closest("td")).not.toHaveClass("break-all");
    expect(copyButton.closest("td")).toHaveClass("whitespace-nowrap");

    await user.click(copyButton);
    expect(copyToClipboard).toHaveBeenCalledWith("0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d");
  });

  it("distinguishes no expiration, future expiration, and expired users", () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-01-10T00:00:00Z"));
    mockUseUsers.mockReturnValue(
      createMockUseUsers({
        data: {
          ...mockUsersResponse,
          users: [
            { ...mockUser, expires_at: null },
            { ...mockAdminUser, expires_at: "2030-01-01T00:00:00Z" },
            { ...mockUser, id: buildUserId("expired-user"), expires_at: "2025-01-01T00:00:00Z" },
          ],
        },
      }),
    );

    render(<UsersPage />);

    expect(screen.getByText("No expiration")).toBeInTheDocument();
    expect(screen.getByText("formatted:2030-01-01T00:00:00Z")).toBeInTheDocument();
    expect(screen.getByText("formatted:2025-01-01T00:00:00Z")).toBeInTheDocument();
    expect(screen.getByText("Expired")).toBeInTheDocument();
    vi.useRealTimers();
  });

  it("keeps secondary user columns out of the compact table and exposes row actions through a menu", async () => {
    const user = userEvent.setup();
    render(<UsersPage />);

    expect(screen.getByRole("columnheader", { name: "ID" })).toHaveClass("hidden", "sm:table-cell");
    expect(screen.getByRole("columnheader", { name: "Email" })).toHaveClass("hidden", "md:table-cell");
    expect(screen.getByRole("columnheader", { name: "Created At" })).toHaveClass("hidden", "lg:table-cell");

    const row = screen.getByText("testuser").closest("tr");
    expect(row).not.toBeNull();
    await user.click(within(requireHtmlElement(row)).getByTestId("user-actions-menu"));

    expect(screen.getByRole("menuitem", { name: "Edit" })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: /Reset password for testuser/ })).toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Delete" })).toBeInTheDocument();

    await user.click(screen.getByRole("menuitem", { name: /Reset password for testuser/ }));
    expect(await screen.findByRole("heading", { name: "Reset user password" })).toBeInTheDocument();
  });

  it("shows loading state", () => {
    mockUseUsers.mockReturnValue(createMockUseUsers({ isLoading: true, data: undefined }));

    render(<UsersPage />);

    expect(screen.getByText("Loading users...")).toBeInTheDocument();
  });

  it("shows error state", () => {
    const error = { detail: [{ loc: [], msg: "Failed to load users", type: "value_error" }] };
    mockUseUsers.mockReturnValue(createMockUseUsers({ error, data: undefined }));

    render(<UsersPage />);

    expect(screen.getByText("Error loading users: Failed to load users")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
  });

  it("opens create user dialog when Add User button is clicked", async () => {
    const user = userEvent.setup();
    render(<UsersPage />);

    await user.click(screen.getByText("Add User"));

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Create User" })).toBeInTheDocument();
  });

  it("renders action buttons for each user", () => {
    render(<UsersPage />);

    // Each user should have edit, reset, and delete buttons (with svg icons)
    const buttons = screen.getAllByRole("button");
    const actionButtons = buttons.filter((button) => button.querySelector("svg"));

    // 3 buttons per user (edit + reset + delete) * 3 users = 9, plus "Add User" button = 10
    expect(actionButtons.length).toBeGreaterThanOrEqual(9);
    const rowActionButtons = [
      ...screen.getAllByTestId("user-edit-button"),
      ...screen.getAllByTestId("user-reset-password-button"),
      ...screen.getAllByTestId("user-delete-button"),
    ];
    for (const button of rowActionButtons) {
      expect(button).not.toHaveClass("border");
    }
  });

  it("displays pagination when multiple pages exist", () => {
    const usersWithPagination = {
      ...mockUsersResponse,
      total: 50,
      total_pages: 3,
    };
    mockUseUsers.mockReturnValue(createMockUseUsers({ data: usersWithPagination }));

    render(<UsersPage />);

    expect(screen.getByText("Page 1 of 3")).toBeInTheDocument();
    expect(screen.getByText("Previous")).toBeInTheDocument();
    expect(screen.getByText("Next")).toBeInTheDocument();
  });

  it("shows correct badge variants for user roles", () => {
    render(<UsersPage />);

    const adminBadges = screen.getAllByText("admin");
    const userBadges = screen.getAllByText("user");

    expect(adminBadges).toHaveLength(2); // username and role badge
    expect(userBadges).toHaveLength(2); // role badges for testuser and inactive users
  });

  it("shows correct badge variants for user status", () => {
    render(<UsersPage />);

    const activeBadges = screen.getAllByText("Active");
    const inactiveBadge = screen.getByText("Inactive");

    expect(activeBadges).toHaveLength(2);
    expect(inactiveBadge).toBeInTheDocument();
  });

  it("opens edit dialog when edit button is clicked for a user", async () => {
    const actingUser = userEvent.setup();
    render(<UsersPage />);

    await actingUser.click(screen.getAllByTestId("user-edit-button")[0]);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Edit User" })).toBeInTheDocument();
  });

  it("resets an edit draft when the same user row is reopened", async () => {
    const actingUser = userEvent.setup();
    render(<UsersPage />);

    const editButton = screen.getAllByTestId("user-edit-button")[0];
    await actingUser.click(editButton);
    await actingUser.clear(screen.getByLabelText(/Username/));
    await actingUser.type(screen.getByLabelText(/Username/), "unsaved");
    await actingUser.click(screen.getByRole("button", { name: "Cancel" }));

    await actingUser.click(editButton);

    expect(screen.getByLabelText(/Username/)).toHaveValue("testuser");
  });

  it("opens delete dialog when delete button is clicked for a non-current user", async () => {
    const actingUser = userEvent.setup();
    // Set current user to a different user so delete is enabled for all rows
    mockUseAuth.mockReturnValue(
      createMockUseAuth({ isAuthenticated: true, user: { ...mockAdminUser, id: buildUserId("other-id") } }),
    );
    render(<UsersPage />);

    await actingUser.click(screen.getAllByTestId("user-delete-button")[0]);

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Delete User" })).toBeInTheDocument();
  });

  it("disables delete button for current user", () => {
    // Set current user to testuser (mockUser) so the delete button for that row is disabled
    mockUseAuth.mockReturnValue(createMockUseAuth({ isAuthenticated: true, user: mockUser }));
    render(<UsersPage />);

    expect(screen.getAllByTestId("user-delete-button")[0]).toBeDisabled();
  });

  it("opens password reset dialog for the selected user", async () => {
    const actingUser = userEvent.setup();
    render(<UsersPage />);

    await actingUser.click(screen.getAllByTestId("user-reset-password-button")[0]);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Reset user password" })).toBeInTheDocument();
    expect(screen.getByText(/Set a new password for testuser/)).toBeInTheDocument();
  });

  it("navigates to next page when Next button is clicked", async () => {
    const user = userEvent.setup();
    const usersWithPagination = {
      ...mockUsersResponse,
      total: 50,
      total_pages: 3,
    };
    mockUseUsers.mockReturnValue(createMockUseUsers({ data: usersWithPagination }));

    render(<UsersPage />);

    await user.click(screen.getByText("Next"));

    expect(mockUseUsers).toHaveBeenCalledWith(expect.objectContaining({ page: 1 }));
  });

  it("navigates to previous page when Previous button is clicked", async () => {
    const user = userEvent.setup();
    const usersWithPagination = {
      ...mockUsersResponse,
      total: 50,
      total_pages: 3,
      page: 2,
    };
    mockUseUsers.mockReturnValue(createMockUseUsers({ data: usersWithPagination }));

    render(<UsersPage />);

    // Click Next to go to page 2 first
    await user.click(screen.getByText("Next"));
    // Now Previous should be enabled on page 2
    await user.click(screen.getByText("Previous"));

    // After going forward and back, we're back at page 0
    expect(mockUseUsers).toHaveBeenCalledWith(expect.objectContaining({ page: 0 }));
  });

  it("shows user count and total in pagination area", () => {
    const usersWithPagination = {
      ...mockUsersResponse,
      total: 50,
      total_pages: 3,
    };
    mockUseUsers.mockReturnValue(createMockUseUsers({ data: usersWithPagination }));

    render(<UsersPage />);

    expect(screen.getByText("Showing 3 of 50 users")).toBeInTheDocument();
  });
});

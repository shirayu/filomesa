import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useUpdateUser } from "@/hooks/api/useUsers";
import { createMockUseUpdateUser, mockUser } from "@/test/mocks/users";
import { render } from "@/test/utils/test-utils";
import { EditUserDialog } from "./EditUserDialog";

vi.mock("@/hooks/api/useUsers", () => ({
  useUpdateUser: vi.fn(),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    toInputValue: (value: string) => value.slice(0, 16),
    fromInputValue: (value: string) => `${value}:00.000Z`,
  }),
}));

describe("EditUserDialog", () => {
  const mutate = vi.fn();
  const onOpenChange = vi.fn();
  const onSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(useUpdateUser).mockReturnValue(createMockUseUpdateUser({ mutate }));
  });

  it("submits only changed fields and runs success callback", async () => {
    const user = userEvent.setup();
    mutate.mockImplementation((_payload, options) => options?.onSuccess?.());
    render(<EditUserDialog open onOpenChange={onOpenChange} user={mockUser} onSuccess={onSuccess} />);

    expect(screen.getByRole("heading", { level: 3, name: "Account details" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Expiration" })).toBeInTheDocument();
    await user.clear(screen.getByLabelText(/Username/));
    await user.type(screen.getByLabelText(/Username/), "updated");
    await user.click(screen.getByRole("button", { name: "Update User" }));

    await waitFor(() => {
      expect(mutate).toHaveBeenCalledWith({ id: mockUser.id, username: "updated" }, expect.any(Object));
    });
    expect(mutate.mock.calls[0][0]).not.toHaveProperty("password");
    expect(onSuccess).toHaveBeenCalledOnce();
  });

  it("does not submit when the user id is missing", async () => {
    const user = userEvent.setup();
    render(<EditUserDialog open onOpenChange={onOpenChange} user={{ ...mockUser, id: null }} onSuccess={onSuccess} />);

    await user.click(screen.getByRole("button", { name: "Update User" }));

    expect(mutate).not.toHaveBeenCalled();
  });

  it("submits a newly selected expiration", async () => {
    const user = userEvent.setup();
    const expirationInput = new Date(Date.now() + 365 * 24 * 60 * 60 * 1000).toISOString().slice(0, 16);
    render(<EditUserDialog open onOpenChange={onOpenChange} user={mockUser} onSuccess={onSuccess} />);

    await user.type(screen.getByLabelText("Expiration"), expirationInput);
    await user.click(screen.getByRole("button", { name: "Update User" }));

    expect(mutate).toHaveBeenCalledWith(
      {
        id: mockUser.id,
        expires_at: `${expirationInput}:00.000Z`,
      },
      expect.any(Object),
    );
  });

  it("submits null only when an existing expiration is explicitly cleared", async () => {
    const user = userEvent.setup();
    const expiration = new Date(Date.now() + 365 * 24 * 60 * 60 * 1000).toISOString();
    const expiringUser = {
      ...mockUser,
      expires_at: expiration,
    };
    render(<EditUserDialog open onOpenChange={onOpenChange} user={expiringUser} onSuccess={onSuccess} />);

    await user.click(screen.getByTestId("user-expiration-clear-button"));
    await user.click(screen.getByRole("button", { name: "Update User" }));

    expect(mutate).toHaveBeenCalledWith({ id: mockUser.id, expires_at: null }, expect.any(Object));
  });

  it("omits an unchanged existing expiration while saving another field", async () => {
    const user = userEvent.setup();
    const expiration = new Date(Date.now() + 365 * 24 * 60 * 60 * 1000).toISOString();
    const expiringUser = {
      ...mockUser,
      expires_at: expiration,
    };
    render(<EditUserDialog open onOpenChange={onOpenChange} user={expiringUser} onSuccess={onSuccess} />);

    await user.clear(screen.getByLabelText(/Username/));
    await user.type(screen.getByLabelText(/Username/), "updated");
    await user.click(screen.getByRole("button", { name: "Update User" }));

    expect(mutate).toHaveBeenCalledWith({ id: mockUser.id, username: "updated" }, expect.any(Object));
  });

  it("submits an unchanged user without an email", async () => {
    const user = userEvent.setup();
    render(
      <EditUserDialog open onOpenChange={onOpenChange} user={{ ...mockUser, email: null }} onSuccess={onSuccess} />,
    );

    await user.click(screen.getByRole("button", { name: "Update User" }));

    expect(mutate).toHaveBeenCalledWith({ id: mockUser.id }, expect.any(Object));
  });

  it("closes from cancel without mutating", async () => {
    const user = userEvent.setup();
    render(<EditUserDialog open onOpenChange={onOpenChange} user={mockUser} onSuccess={onSuccess} />);

    await user.click(screen.getByRole("button", { name: "Cancel" }));

    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(mutate).not.toHaveBeenCalled();
  });

  it("starts a fresh draft when the same user is reopened", async () => {
    const user = userEvent.setup();
    const { rerender } = render(
      <EditUserDialog open onOpenChange={onOpenChange} user={mockUser} onSuccess={onSuccess} />,
    );

    await user.clear(screen.getByLabelText(/Username/));
    await user.type(screen.getByLabelText(/Username/), "unsaved");
    await user.click(screen.getByRole("button", { name: "Cancel" }));

    rerender(<EditUserDialog open={false} onOpenChange={onOpenChange} user={mockUser} onSuccess={onSuccess} />);
    rerender(<EditUserDialog open onOpenChange={onOpenChange} user={mockUser} onSuccess={onSuccess} />);

    expect(screen.getByLabelText(/Username/)).toHaveValue("testuser");
  });
});

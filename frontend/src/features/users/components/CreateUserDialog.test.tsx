import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useUsersModule from "@/hooks/api/useUsers";
import { createMockUseCreateUser, mockDuplicateEmailError } from "@/test/mocks/users";
import { render } from "@/test/utils/test-utils";
import { CreateUserDialog } from "./CreateUserDialog";

// Mock the hooks
vi.mock("@/hooks/api/useUsers", () => ({
  useCreateUser: vi.fn(),
}));

vi.mock("@/lib/datetime", () => ({
  useDateTime: () => ({
    toInputValue: (value: string) => value.slice(0, 16),
    fromInputValue: (value: string) => `${value}:00.000Z`,
  }),
}));

// Mock sonner toast
vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

describe("CreateUserDialog", () => {
  const mockUseCreateUser = vi.mocked(useUsersModule.useCreateUser);
  const mockOnSuccess = vi.fn();
  const mockOnOpenChange = vi.fn();
  const mockMutate = vi.fn();

  const defaultProps = {
    open: true,
    onOpenChange: mockOnOpenChange,
    onSuccess: mockOnSuccess,
  };

  beforeEach(() => {
    vi.clearAllMocks();
    // Suppress React warnings during tests
    vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.spyOn(console, "error").mockImplementation(() => {});
    mockUseCreateUser.mockReturnValue(createMockUseCreateUser({ mutate: mockMutate }));
  });

  it("renders dialog with form fields", () => {
    render(<CreateUserDialog {...defaultProps} />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Create User" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Account details" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Expiration" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Username/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Email/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Password/)).toBeInTheDocument();
    expect(screen.getByText("Role")).toBeInTheDocument();
    expect(screen.getByRole("combobox")).toBeInTheDocument();
    expect(screen.getByLabelText("Expiration")).toHaveValue("");
  });

  it("submits form with correct data", async () => {
    const user = userEvent.setup();
    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Email/), "newuser@example.com");
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    expect(mockMutate).toHaveBeenCalledWith(
      {
        username: "newuser",
        email: "newuser@example.com",
        password: "Password123!",
        role: "user",
        expires_at: null,
      },
      expect.any(Object),
    );
  });

  it("rejects a password that does not meet the generated complexity contract", async () => {
    const user = userEvent.setup();
    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Password/), "password123");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("shows required messages when submitted empty", async () => {
    const user = userEvent.setup();
    render(<CreateUserDialog {...defaultProps} />);

    await user.click(screen.getByRole("button", { name: "Create User" }));

    expect(screen.getByText("Username is required")).toBeInTheDocument();
    expect(screen.getByText("Password is required")).toBeInTheDocument();
    expect(mockMutate).not.toHaveBeenCalled();
  });

  it("submits form without email when not provided", async () => {
    const user = userEvent.setup();
    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    expect(mockMutate).toHaveBeenCalledWith(
      {
        username: "newuser",
        password: "Password123!",
        role: "user",
        expires_at: null,
      },
      expect.any(Object),
    );
  });

  it("submits form without email after the email is cleared", async () => {
    const user = userEvent.setup();
    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Email/), "old@example.com");
    await user.clear(screen.getByLabelText(/Email/));
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    expect(mockMutate).toHaveBeenCalledWith(
      {
        username: "newuser",
        password: "Password123!",
        role: "user",
        expires_at: null,
      },
      expect.any(Object),
    );
  });

  it("submits the selected expiration as an ISO datetime", async () => {
    const user = userEvent.setup();
    const expirationInput = new Date(Date.now() + 365 * 24 * 60 * 60 * 1000).toISOString().slice(0, 16);
    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.type(screen.getByLabelText("Expiration"), expirationInput);
    await user.click(screen.getByRole("button", { name: "Create User" }));

    expect(mockMutate).toHaveBeenCalledWith(
      expect.objectContaining({
        expires_at: `${expirationInput}:00.000Z`,
      }),
      expect.any(Object),
    );
  });

  it("calls onSuccess when user creation succeeds", async () => {
    const user = userEvent.setup();

    // Mock successful mutation
    mockMutate.mockImplementation((_userData, options) => {
      options?.onSuccess?.();
    });

    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    expect(mockOnSuccess).toHaveBeenCalled();
  });

  it("does not call onSuccess when user creation fails", async () => {
    const user = userEvent.setup();

    // Mock failed mutation
    mockMutate.mockImplementation((_userData, options) => {
      options?.onError?.(mockDuplicateEmailError);
    });

    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Email/), "existing@example.com");
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    await waitFor(() => {
      // Dialog should remain open when there's an error
      expect(mockOnSuccess).not.toHaveBeenCalled();
    });
  });

  it("does not call onSuccess when error has no detail", async () => {
    const user = userEvent.setup();

    // Mock failed mutation with error without detail
    mockMutate.mockImplementation((_userData, options) => {
      options?.onError?.({});
    });

    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    await waitFor(() => {
      expect(mockOnSuccess).not.toHaveBeenCalled();
    });
  });

  it("calls onSuccess after successful resubmission", async () => {
    const user = userEvent.setup();

    // First submission fails
    mockMutate.mockImplementationOnce((_userData, options) => {
      options?.onError?.(mockDuplicateEmailError);
    });

    render(<CreateUserDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Username/), "newuser");
    await user.type(screen.getByLabelText(/Email/), "existing@example.com");
    await user.type(screen.getByLabelText(/Password/), "Password123!");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    await waitFor(() => {
      expect(mockOnSuccess).not.toHaveBeenCalled();
    });

    // Second submission succeeds
    mockMutate.mockImplementationOnce((_userData, options) => {
      options?.onSuccess?.();
    });

    await user.clear(screen.getByLabelText(/Email/));
    await user.type(screen.getByLabelText(/Email/), "newemail@example.com");
    await user.click(screen.getByRole("button", { name: "Create User" }));

    await waitFor(() => {
      expect(mockOnSuccess).toHaveBeenCalled();
    });
  });

  it("shows loading state during submission", () => {
    mockUseCreateUser.mockReturnValue(createMockUseCreateUser({ isPending: true }));

    render(<CreateUserDialog {...defaultProps} />);

    expect(screen.getByText("Creating...")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Creating..." })).toBeDisabled();
  });

  it("closes dialog when Cancel button is clicked", async () => {
    const user = userEvent.setup();
    render(<CreateUserDialog {...defaultProps} />);

    await user.click(screen.getByText("Cancel"));

    expect(mockOnOpenChange).toHaveBeenCalledWith(false);
  });
});

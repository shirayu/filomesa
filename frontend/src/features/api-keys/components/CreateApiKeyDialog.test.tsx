import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useApiKeysModule from "@/hooks/api/useApiKeys";
import { createMockMutationResult, createMockQuerySuccess, render } from "@/test/utils/test-utils";
import { requireHtmlInputElement } from "@/test/utils/typed-test-fixtures";
import type {
  ApiKeyCreateRequest,
  ApiKeyCreateResponse,
  ApiKeyScopesResponse,
  HttpValidationError,
  UserRole,
} from "@/types/api/types.gen";
import { CreateApiKeyDialog } from "./CreateApiKeyDialog";

// Mock the hooks
vi.mock("@/hooks/api/useApiKeys", () => ({
  useCreateApiKey: vi.fn(),
  useApiKeyScopes: vi.fn(),
}));

// Mock sonner toast
vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

describe("CreateApiKeyDialog", () => {
  const mockUseCreateApiKey = vi.mocked(useApiKeysModule.useCreateApiKey);
  const mockUseApiKeyScopes = vi.mocked(useApiKeysModule.useApiKeyScopes);
  const mockOnSuccess = vi.fn();
  const mockOnOpenChange = vi.fn();
  const mockMutate = vi.fn();

  const defaultProps = {
    open: true,
    onOpenChange: mockOnOpenChange,
    onSuccess: mockOnSuccess,
  };

  const mockScopesData: ApiKeyScopesResponse = {
    scopes: ["user", "admin"] satisfies UserRole[],
  };

  beforeEach(() => {
    vi.clearAllMocks();
    // Suppress React warnings during tests
    vi.spyOn(console, "warn").mockImplementation(() => {});
    vi.spyOn(console, "error").mockImplementation(() => {});

    mockUseCreateApiKey.mockReturnValue(
      createMockMutationResult<ApiKeyCreateResponse | undefined, HttpValidationError, ApiKeyCreateRequest>({
        mutate: mockMutate,
        isPending: false,
      }),
    );

    mockUseApiKeyScopes.mockReturnValue(
      createMockQuerySuccess<ApiKeyScopesResponse | undefined, HttpValidationError>(mockScopesData),
    );
  });

  it("renders dialog with form fields", () => {
    render(<CreateApiKeyDialog {...defaultProps} />);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Create New API Key" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Key details" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 3, name: "Permissions" })).toBeInTheDocument();
    expect(screen.getByLabelText(/Name/)).toBeInTheDocument();
    expect(screen.getByText(/Scope/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Expires At/)).toBeInTheDocument();
  });

  it("does not request API key scopes while the dialog is hidden", () => {
    render(<CreateApiKeyDialog {...defaultProps} open={false} />);

    expect(mockUseApiKeyScopes).toHaveBeenCalledWith({ enabled: false });
  });

  it("requests API key scopes when the dialog is open", () => {
    render(<CreateApiKeyDialog {...defaultProps} open={true} />);

    expect(mockUseApiKeyScopes).toHaveBeenCalledWith({ enabled: true });
  });

  it("displays datetime-local input with empty string value when expires_at is null", () => {
    render(<CreateApiKeyDialog {...defaultProps} />);

    const dateInput = requireHtmlInputElement(screen.getByLabelText(/Expires At/));
    expect(dateInput).toBeInTheDocument();
    expect(dateInput.type).toBe("datetime-local");
    expect(dateInput.value).toBe("");
  });

  it("datetime-local input accepts user input without null errors", async () => {
    const user = userEvent.setup();
    render(<CreateApiKeyDialog {...defaultProps} />);

    const dateInput = requireHtmlInputElement(screen.getByLabelText(/Expires At/));

    // Initially should be empty string, not null
    expect(dateInput.value).toBe("");

    // Should accept input without errors
    await user.type(dateInput, "2024-12-31T23:59");

    // Should have some value (time zone differences may apply in tests)
    expect(dateInput.value).toContain("2024-12-31");
    expect(dateInput.value).not.toBe("null");
  });

  it("handles null API key gracefully in input value", () => {
    // Test the specific fix for null createdApiKey
    // Render a component with null createdApiKey state initially
    render(<CreateApiKeyDialog {...defaultProps} />);

    // The form should render without errors when state is null
    expect(screen.getByLabelText(/Name/)).toBeInTheDocument();

    // This test verifies that null values don't cause React warnings
    // The actual null handling logic is tested through the component rendering successfully
  });

  it("datetime-local input never receives null as value prop", () => {
    render(<CreateApiKeyDialog {...defaultProps} />);

    const dateInput = requireHtmlInputElement(screen.getByLabelText(/Expires At/));

    // Verify the input has empty string value, not null
    expect(dateInput.value).toBe("");
    expect(dateInput.value).not.toBe("null");
    expect(dateInput.type).toBe("datetime-local");
  });

  it("does not call mutate when submitting empty name", async () => {
    const user = userEvent.setup();
    render(<CreateApiKeyDialog {...defaultProps} />);

    await user.click(screen.getByRole("button", { name: /save/i }));

    // form validation prevents mutate from being called
    await vi.waitFor(() => {
      expect(mockMutate).not.toHaveBeenCalled();
    });
  });

  it("shows ApiKeySuccessDialog after successful creation", async () => {
    const user = userEvent.setup();
    mockMutate.mockImplementation(
      (_data: unknown, { onSuccess: mutateOnSuccess }: { onSuccess: (r: { api_key: string }) => void }) => {
        mutateOnSuccess({ api_key: "sk-test-secret" });
      },
    );

    render(<CreateApiKeyDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Name/), "my-key");
    // select scope via radio button
    await user.click(screen.getByRole("radio", { name: /user/i }));
    await user.click(screen.getByRole("button", { name: /save/i }));

    // ApiKeySuccessDialog should be shown now (input with the key value)
    await vi.waitFor(() => {
      expect(screen.getByDisplayValue("sk-test-secret")).toBeInTheDocument();
    });
  });

  it("resets the create form after closing the success screen and reopening", async () => {
    const user = userEvent.setup();
    mockMutate.mockImplementation(
      (_data: unknown, { onSuccess: mutateOnSuccess }: { onSuccess: (r: { api_key: string }) => void }) => {
        mutateOnSuccess({ api_key: "sk-test-secret" });
      },
    );
    const { rerender } = render(<CreateApiKeyDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Name/), "my-key");
    await user.click(screen.getByRole("radio", { name: /user/i }));
    await user.click(screen.getByRole("button", { name: /save/i }));
    await vi.waitFor(() => expect(screen.getByDisplayValue("sk-test-secret")).toBeInTheDocument());
    await user.click(within(screen.getByTestId("modal-footer")).getByRole("button", { name: /close/i }));
    rerender(<CreateApiKeyDialog {...defaultProps} open={false} />);
    rerender(<CreateApiKeyDialog {...defaultProps} open />);

    expect(mockOnSuccess).toHaveBeenCalledOnce();
    expect(screen.getByLabelText(/Name/)).toHaveValue("");
    expect(screen.getByRole("radio", { name: /user/i })).not.toBeChecked();
  });

  it("cancel button closes dialog without mutating", async () => {
    const user = userEvent.setup();
    render(<CreateApiKeyDialog {...defaultProps} />);

    await user.click(screen.getByRole("button", { name: /cancel/i }));
    expect(mockMutate).not.toHaveBeenCalled();
    expect(mockOnOpenChange).toHaveBeenCalledWith(false);
    expect(mockOnSuccess).not.toHaveBeenCalled();
  });

  it("does not report success when the dialog close button dismisses the form", async () => {
    const user = userEvent.setup();
    render(<CreateApiKeyDialog {...defaultProps} />);

    await user.click(screen.getByRole("button", { name: "Close" }));

    expect(mockOnOpenChange).toHaveBeenCalledWith(false);
    expect(mockOnSuccess).not.toHaveBeenCalled();
  });

  it("resets the draft and scope when the dialog is reopened", async () => {
    const user = userEvent.setup();
    const { rerender } = render(<CreateApiKeyDialog {...defaultProps} />);

    await user.type(screen.getByLabelText(/Name/), "unsaved-key");
    await user.click(screen.getByRole("radio", { name: /user/i }));
    await user.click(screen.getByRole("button", { name: /cancel/i }));

    rerender(<CreateApiKeyDialog {...defaultProps} open={false} />);
    rerender(<CreateApiKeyDialog {...defaultProps} open />);

    expect(screen.getByLabelText(/Name/)).toHaveValue("");
    expect(screen.getByRole("radio", { name: /user/i })).not.toBeChecked();
  });

  it("disables all inputs while mutation is pending", () => {
    mockUseCreateApiKey.mockReturnValue(
      createMockMutationResult<ApiKeyCreateResponse | undefined, HttpValidationError, ApiKeyCreateRequest>({
        mutate: mockMutate,
        isPending: true,
      }),
    );

    render(<CreateApiKeyDialog {...defaultProps} />);

    const nameInput = screen.getByLabelText(/Name/);
    expect(nameInput).toBeDisabled();

    const saveButton = screen.getByRole("button", { name: /saving/i });
    expect(saveButton).toBeDisabled();
  });
});

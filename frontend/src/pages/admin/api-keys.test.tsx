import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ROUTES } from "@/constants/routes.gen";
import { useAllApiKeys, useApiKeys } from "@/hooks/api/useApiKeys";
import { useAuth } from "@/hooks/auth/useAuth";
import { createMockUseAuth } from "@/test/mocks/auth";
import { buildApiKeyId, buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockQueryError, createMockQueryLoading, createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type { ApiKeyInfo, ApiKeyListResponse, HttpValidationError } from "@/types/api/types.gen";
import { ApiKeysPage } from "./api-keys";

vi.mock("@/hooks/api/useApiKeys", () => ({
  useApiKeys: vi.fn(),
  useAllApiKeys: vi.fn(),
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

vi.mock("@/features/api-keys/components/CreateApiKeyDialog", () => ({
  CreateApiKeyDialog: ({ open, onSuccess }: { open: boolean; onSuccess: () => void }) =>
    open ? (
      <div role="dialog" data-testid="create-api-key-dialog">
        <button type="button" onClick={onSuccess}>
          create-success
        </button>
      </div>
    ) : null,
}));

vi.mock("@/features/api-keys/components/DeactivateApiKeyDialog", () => ({
  DeactivateApiKeyDialog: ({
    open,
    apiKey,
    onSuccess,
  }: {
    open: boolean;
    apiKey: ApiKeyInfo | null;
    onSuccess: () => void;
  }) =>
    open ? (
      <div role="dialog" data-testid="deactivate-api-key-dialog">
        <span>{apiKey?.name}</span>
        <button type="button" onClick={onSuccess}>
          deactivate-success
        </button>
      </div>
    ) : null,
}));

const refetchUser = vi.fn();
const refetchAll = vi.fn();

const createKey = (overrides: Partial<ApiKeyInfo> = {}): ApiKeyInfo => ({
  id: buildApiKeyId("key-active"),
  name: "Active key",
  scope: "user",
  is_active: true,
  last_used_at: null,
  expires_at: null,
  created_at: "2026-01-01T00:00:00Z",
  created_by: buildUserId("user-1"),
  created_by_username: null,
  ...overrides,
});

describe("ApiKeysPage", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.setSystemTime(new Date("2026-01-10T00:00:00Z"));
    vi.mocked(useAuth).mockReturnValue(
      createMockUseAuth({
        user: { id: buildUserId("user-1"), username: "alice", email: null, role: "user", is_active: true },
        isAuthenticated: true,
      }),
    );
    vi.mocked(useApiKeys).mockReturnValue(
      createMockQuerySuccess<ApiKeyListResponse | undefined, HttpValidationError>(
        { api_keys: [createKey()] },
        {
          refetch: refetchUser,
        },
      ),
    );
    vi.mocked(useAllApiKeys).mockReturnValue(
      createMockQuerySuccess<ApiKeyListResponse | undefined, HttpValidationError>(
        { api_keys: [] },
        {
          refetch: refetchAll,
        },
      ),
    );
  });

  it("renders user keys and opens create/deactivate dialogs", async () => {
    const user = userEvent.setup();
    render(<ApiKeysPage />);

    expect(screen.getByRole("heading", { name: "API Keys", level: 1 })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "API Keys", level: 2 })).not.toBeInTheDocument();
    expect(screen.getByText("Active key")).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("Never used")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Create API Key" }));
    await user.click(screen.getByRole("button", { name: "create-success" }));
    expect(refetchUser).toHaveBeenCalledOnce();

    await user.click(screen.getByTestId("api-key-deactivate-button"));
    expect(screen.getByTestId("deactivate-api-key-dialog")).toHaveTextContent("Active key");
    await user.click(screen.getByRole("button", { name: "deactivate-success" }));
    expect(refetchUser).toHaveBeenCalledTimes(2);
  });

  it("uses all API keys for admins and separates inactive keys", async () => {
    const user = userEvent.setup();
    vi.mocked(useAuth).mockReturnValue(
      createMockUseAuth({
        user: { id: buildUserId("admin-1"), username: "root", email: null, role: "admin", is_active: true },
        isAuthenticated: true,
      }),
    );
    vi.mocked(useAllApiKeys).mockReturnValue(
      createMockQuerySuccess<ApiKeyListResponse | undefined, HttpValidationError>(
        {
          api_keys: [
            createKey({ id: buildApiKeyId("key-expired"), name: "Expired key", expires_at: "2026-01-01T00:00:00Z" }),
            createKey({
              id: buildApiKeyId("key-inactive"),
              name: "Inactive key",
              is_active: false,
              created_by: buildUserId("user-2"),
              created_by_username: "bob",
            }),
          ],
        },
        { refetch: refetchAll },
      ),
    );

    render(<ApiKeysPage />);

    expect(screen.getByText("No API keys found")).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Inactive (2)" }));
    expect(screen.getByText("Expired key")).toBeInTheDocument();
    expect(screen.getByText("Inactive key")).toBeInTheDocument();
    expect(screen.getByText(`bob (${buildUserId("user-2")})`)).toBeInTheDocument();
  });

  it("renders loading and error states from the selected hook", () => {
    vi.mocked(useApiKeys).mockReturnValue(createMockQueryLoading<ApiKeyListResponse, HttpValidationError>());
    const first = render(<ApiKeysPage />);
    expect(screen.getByText("Loading...")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
    first.unmount();

    vi.mocked(useApiKeys).mockReturnValue(
      createMockQueryError<ApiKeyListResponse, HttpValidationError>({
        detail: [{ loc: [], msg: "boom", type: "value_error" }],
      }),
    );
    render(<ApiKeysPage />);
    expect(screen.getByText("Failed to load API keys")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Admin Dashboard" })).toHaveAttribute("href", ROUTES.ADMIN_ROOT);
  });
});

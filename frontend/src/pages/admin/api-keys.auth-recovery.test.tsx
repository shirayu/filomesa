import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildApiKeyId, buildUserId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import { AUTH_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ApiKeyInfo } from "@/types/api/types.gen";
import { ApiKeysPage } from "./api-keys";

const mocks = vi.hoisted(() => ({
  listApiKeys: vi.fn(),
  listAllApiKeys: vi.fn(),
  deactivateApiKey: vi.fn(),
}));

vi.mock("@/types/api/sdk.gen", async () => {
  const actual = await vi.importActual<typeof import("@/types/api/sdk.gen")>("@/types/api/sdk.gen");
  return {
    ...actual,
    listApiKeysAuthKeysGet: (...args: unknown[]) => mocks.listApiKeys(...args),
    listAllApiKeysApiAdminKeysGet: (...args: unknown[]) => mocks.listAllApiKeys(...args),
    deactivateApiKeyAuthKeysApiKeyIdDelete: (...args: unknown[]) => mocks.deactivateApiKey(...args),
  };
});

vi.mock("@/hooks/auth/useAuth", () => ({
  useAuth: () => ({
    user: { id: buildUserId("user-1"), username: "alice", email: null, role: "user", is_active: true },
    authStatus: "authenticated",
    isAuthenticated: true,
    isLoading: false,
    login: vi.fn(),
    logout: vi.fn(),
    loginError: null,
    isLoggingIn: false,
    isLoggingOut: false,
  }),
}));

vi.mock("@/hooks/usePageTitle", () => ({
  usePageTitle: vi.fn(),
}));

const apiKey: ApiKeyInfo = {
  id: buildApiKeyId("api-key-4"),
  name: "My Key",
  scope: "user",
  is_active: true,
  last_used_at: null,
  expires_at: null,
  created_at: "2024-01-01T00:00:00Z",
  created_by: buildUserId("user-1"),
  created_by_username: null,
};

const successResponse = (apiKeys: ApiKeyInfo[]) => ({
  data: { api_keys: apiKeys },
  error: undefined,
  response: new Response(),
  request: new Request("http://test"),
});

describe("ApiKeysPage auth recovery", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mocks.listApiKeys.mockResolvedValue(successResponse([apiKey]));
    mocks.listAllApiKeys.mockResolvedValue(successResponse([]));
  });

  it("does not refetch the selected list after deactivation returns a business error", async () => {
    mocks.deactivateApiKey.mockRejectedValue({
      error_code: AUTH_ERROR_CODE.API_KEY_NOT_FOUND,
      category: "auth",
    });
    const user = userEvent.setup();

    render(<ApiKeysPage />);

    await user.click(await screen.findByTestId("api-key-deactivate-button"));
    await user.click(screen.getByRole("button", { name: "Deactivate" }));

    await waitFor(() => expect(mocks.deactivateApiKey).toHaveBeenCalledOnce());
    expect(mocks.listApiKeys).toHaveBeenCalledOnce();
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
  });
});

import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AUTH_ERROR_CODE } from "@/types/api/contracts.gen";
import { CreateApiKeyDialog } from "./CreateApiKeyDialog";

const mocks = vi.hoisted(() => ({
  createApiKey: vi.fn(),
  getApiKeyScopes: vi.fn(),
}));

vi.mock("@/types/api/sdk.gen", async () => {
  const actual = await vi.importActual<typeof import("@/types/api/sdk.gen")>("@/types/api/sdk.gen");
  return {
    ...actual,
    createApiKeyAuthKeysPost: (...args: unknown[]) => mocks.createApiKey(...args),
    getApiKeyScopesAuthKeysScopesGet: (...args: unknown[]) => mocks.getApiKeyScopes(...args),
  };
});

describe("CreateApiKeyDialog auth recovery", () => {
  const onOpenChange = vi.fn();
  const onSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mocks.getApiKeyScopes.mockResolvedValue({ data: { scopes: ["user", "admin"] } });
  });

  it("does not hand off a secret or report success after a limit business error", async () => {
    const businessError = {
      error_code: AUTH_ERROR_CODE.API_KEY_LIMIT_EXCEEDED,
      category: "auth",
    };
    mocks.createApiKey.mockRejectedValue(businessError);
    const user = userEvent.setup();

    render(<CreateApiKeyDialog open onOpenChange={onOpenChange} onSuccess={onSuccess} />);

    await user.type(screen.getByLabelText(/Name/), "my-key");
    await user.click(screen.getByRole("radio", { name: /user/i }));
    await user.click(screen.getByRole("button", { name: /save/i }));

    await waitFor(() => expect(mocks.createApiKey).toHaveBeenCalledOnce());
    expect(screen.queryByDisplayValue("secret-key-value")).not.toBeInTheDocument();
    expect(onOpenChange).not.toHaveBeenCalled();
    expect(onSuccess).not.toHaveBeenCalled();
  });
});

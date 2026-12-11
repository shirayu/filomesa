import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildApiKeyId, buildUserId } from "@/test/utils/semantic-type-builders";
import { AUTH_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ApiKeyInfo } from "@/types/api/types.gen";
import { DeactivateApiKeyDialog } from "./DeactivateApiKeyDialog";

const mocks = vi.hoisted(() => ({
  deactivateApiKey: vi.fn(),
}));

vi.mock("@/types/api/sdk.gen", async () => {
  const actual = await vi.importActual<typeof import("@/types/api/sdk.gen")>("@/types/api/sdk.gen");
  return {
    ...actual,
    deactivateApiKeyAuthKeysApiKeyIdDelete: (...args: unknown[]) => mocks.deactivateApiKey(...args),
  };
});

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

describe("DeactivateApiKeyDialog auth recovery", () => {
  const onOpenChange = vi.fn();
  const onSuccess = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("keeps the dialog open and does not report success after a missing-key business error", async () => {
    const businessError = {
      error_code: AUTH_ERROR_CODE.API_KEY_NOT_FOUND,
      category: "auth",
    };
    mocks.deactivateApiKey.mockRejectedValue(businessError);
    const user = userEvent.setup();

    render(<DeactivateApiKeyDialog open onOpenChange={onOpenChange} apiKey={apiKey} onSuccess={onSuccess} />);

    await user.click(screen.getByRole("button", { name: "Deactivate" }));

    await waitFor(() => expect(mocks.deactivateApiKey).toHaveBeenCalledOnce());
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
    expect(onSuccess).not.toHaveBeenCalled();
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
  });
});

import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createTestConfigCapture } from "@/test/utils/test-utils";
import type { ChangePasswordRequest } from "@/types/api/types.gen";
import { useChangePassword } from "./useAccount";

const mockUseApiMutation = vi.fn();
const mockChangePassword = vi.fn();

vi.mock("./useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  changePasswordApiUsersMePasswordPut: (...args: unknown[]) => mockChangePassword(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("useChangePassword", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("disables auth recovery for the credential mutation", async () => {
    const configCapture = createTestConfigCapture<{
      mutationFn: (body: ChangePasswordRequest) => Promise<void>;
      authRecoveryPolicy: { mode: "disabled" };
    }>();
    mockUseApiMutation.mockImplementation(configCapture.capture);
    mockChangePassword.mockResolvedValue({ data: undefined });

    renderHook(() => useChangePassword());
    const config = configCapture.get();

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({ authRecoveryPolicy: { mode: "disabled" } }),
    );

    const payload: ChangePasswordRequest = {
      current_password: "CurrentPass123!",
      new_password: "NewPassword456!",
    };
    await expect(config.mutationFn(payload)).resolves.toBeUndefined();
    expect(mockChangePassword).toHaveBeenCalledWith({
      client: { name: "api-client" },
      body: payload,
    });
  });
});

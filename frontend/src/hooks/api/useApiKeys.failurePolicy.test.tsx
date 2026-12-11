import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useCreateApiKey, useDeactivateApiKey } from "./useApiKeys";

const mockUseApiMutation = vi.fn((config: unknown) => config);

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) =>
      ({
        "apiKeys.errors.createFailed": "localized create failure",
        "apiKeys.errors.deactivateFailed": "localized deactivate failure",
      })[key] ?? key,
  }),
}));

describe("API key mutation failure ownership", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("reports create and deactivate failures from the hook-level mutation lifecycle", () => {
    renderHook(() => ({ create: useCreateApiKey(), deactivate: useDeactivateApiKey() }));

    expect(mockUseApiMutation.mock.calls.map(([config]) => config)).toEqual([
      expect.objectContaining({
        failurePolicy: {
          kind: "report",
          source: "auth",
          operationMessage: "localized create failure",
          dedupeScope: "api-key-create",
        },
        authRecoveryPolicy: { mode: "disabled" },
      }),
      expect.objectContaining({
        failurePolicy: {
          kind: "report",
          source: "auth",
          operationMessage: "localized deactivate failure",
          dedupeScope: "api-key-deactivate",
        },
        authRecoveryPolicy: { mode: "disabled" },
      }),
    ]);
  });
});

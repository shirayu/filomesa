import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useGenerateMultipleTitles } from "./useChatSessionTitleQueries";

const mockUseApiMutation = vi.fn((config: unknown) => config);

vi.mock("@/hooks/api/useApiMutation", () => ({
  useApiMutation: (config: unknown) => mockUseApiMutation(config),
}));

vi.mock("@/hooks/useUserSetting", () => ({
  useUserSetting: () => ({
    setting: {
      auto_multiple_title_generation_prompt: "prompt",
      auto_multiple_title_generation_max_tokens: 2000,
      title_generation_context_max_chars: 3000,
    },
  }),
}));

vi.mock("@/hooks/resources/useModelControl", () => ({
  useModelControl: () => ({ runWithModelLease: (_model: unknown, operation: () => Promise<unknown>) => operation() }),
}));

vi.mock("@/hooks/resources/useModels", () => ({
  useModels: () => ({ availableModels: [] }),
}));

describe("multiple title mutation failure ownership", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("leaves failure reporting to the caller instead of the hook-level mutation lifecycle", () => {
    renderHook(() => useGenerateMultipleTitles());

    expect(mockUseApiMutation).toHaveBeenCalledWith(
      expect.objectContaining({
        failurePolicy: { kind: "handled" },
      }),
    );
  });
});

import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useAdminMediaScanRunsModule from "@/features/admin-media/hooks/useAdminMediaScanRuns";
import { buildScanRunId, buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type {
  AdminMediaCreateScanRunRequest,
  AdminMediaScanRunListResponse,
  AdminMediaScanRunResponse,
  HttpValidationError,
} from "@/types/api/types.gen";
import { AdminMediaScanRunsPage } from "./root";

vi.mock("@/features/admin-media/hooks/useAdminMediaScanRuns", () => ({
  useAdminMediaScanRuns: vi.fn(),
  useCreateAdminMediaScanRun: vi.fn(),
}));

const listResponse: AdminMediaScanRunListResponse = { items: [], next_cursor: null };

describe("AdminMediaScanRunsPage", () => {
  const mockUseAdminMediaScanRuns = vi.mocked(useAdminMediaScanRunsModule.useAdminMediaScanRuns);
  const mockUseCreateAdminMediaScanRun = vi.mocked(useAdminMediaScanRunsModule.useCreateAdminMediaScanRun);
  const mutateAsync = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAdminMediaScanRuns.mockReturnValue(createMockQuerySuccess(listResponse));
    mockUseCreateAdminMediaScanRun.mockReturnValue(
      createMockMutationResult<
        AdminMediaScanRunResponse | undefined,
        HttpValidationError,
        AdminMediaCreateScanRunRequest
      >({
        mutateAsync,
        isPending: false,
      }),
    );
  });

  it("requires and sends a reason when creating a scan run", async () => {
    const user = userEvent.setup();
    const result = {
      scan_run_id: buildScanRunId(),
      actor_user_id: buildUserId(),
      status: "completed",
      criteria: {},
      summary: null,
      error_message: null,
      created_at: "2026-01-01T00:00:00Z",
      started_at: "2026-01-01T00:00:00Z",
      completed_at: "2026-01-01T00:00:00Z",
    } satisfies AdminMediaScanRunResponse;
    mutateAsync.mockResolvedValue(result);
    render(<AdminMediaScanRunsPage />);

    await user.click(screen.getByRole("button", { name: "Run scan" }));
    const dialog = within(screen.getByRole("alertdialog"));
    const confirmButton = dialog.getByRole("button", { name: "Run scan" });
    expect(confirmButton).toBeDisabled();

    await user.type(dialog.getByLabelText("Reason"), "routine integrity scan");
    await user.click(confirmButton);

    expect(mutateAsync).toHaveBeenCalledWith({ reason: "routine integrity scan" });
  });
});

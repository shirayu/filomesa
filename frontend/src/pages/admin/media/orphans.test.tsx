import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useAdminMediaOrphansModule from "@/features/admin-media/hooks/useAdminMediaOrphans";
import {
  buildByteSize,
  buildOperationId,
  buildOrphanCandidateId,
  buildUserId,
} from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type {
  AdminMediaDeleteOrphansRequest,
  AdminMediaOperationResponse,
  AdminMediaOrphanItem,
  AdminMediaOrphanListResponse,
  HttpValidationError,
} from "@/types/api/types.gen";
import { AdminMediaOrphansPage } from "./orphans";

vi.mock("@/features/admin-media/hooks/useAdminMediaOrphans", () => ({
  useAdminMediaOrphans: vi.fn(),
  useDeleteAdminMediaOrphans: vi.fn(),
}));

const orphanId = buildOrphanCandidateId();
const orphan: AdminMediaOrphanItem = {
  orphan_candidate_id: orphanId,
  storage_key: {
    storage_key_digest: "digest",
    key_prefix: "media/system/",
    key_suffix: "orphan.png",
  },
  owner_user_id: buildUserId(),
  size_bytes: buildByteSize(100),
  last_modified: "2026-01-01T00:00:00Z",
};

const listResponse: AdminMediaOrphanListResponse = {
  items: [orphan],
  next_cursor: "next-page-cursor",
  scanned_count: 1,
  truncated: true,
};

describe("AdminMediaOrphansPage", () => {
  const mockUseAdminMediaOrphans = vi.mocked(useAdminMediaOrphansModule.useAdminMediaOrphans);
  const mockUseDeleteAdminMediaOrphans = vi.mocked(useAdminMediaOrphansModule.useDeleteAdminMediaOrphans);
  const mutateAsync = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAdminMediaOrphans.mockReturnValue(createMockQuerySuccess(listResponse));
    mockUseDeleteAdminMediaOrphans.mockReturnValue(
      createMockMutationResult<
        AdminMediaOperationResponse | undefined,
        HttpValidationError,
        AdminMediaDeleteOrphansRequest
      >({
        mutateAsync,
        isPending: false,
      }),
    );
  });

  it("uses the current list cursor, not next_cursor, when deleting selected orphans", async () => {
    const user = userEvent.setup();
    const result: AdminMediaOperationResponse = {
      operation_id: buildOperationId(),
      operation_kind: "delete_orphaned_storage",
      dry_run: false,
      matched_count: 1,
      deleted_count: 1,
      skipped_count: 0,
      failed_count: 0,
      total_size_bytes: buildByteSize(100),
      items: [],
    };
    mutateAsync.mockResolvedValue(result);
    render(<AdminMediaOrphansPage />);

    await user.click(screen.getByText(/orphan\.png/));
    await user.click(screen.getByRole("button", { name: "Delete selected" }));
    await user.type(screen.getByLabelText("Reason"), "remove stale object");
    await user.click(screen.getByRole("button", { name: "Delete orphans" }));

    expect(mutateAsync).toHaveBeenCalledWith({
      dry_run: false,
      reason: "remove stale object",
      orphan_candidate_ids: [orphanId],
      cursor: undefined,
    });
  });

  it("loads the next cursor and includes the current cursor in dry-run and confirm requests", async () => {
    const user = userEvent.setup();
    const dryRunResult: AdminMediaOperationResponse = {
      operation_id: buildOperationId(),
      operation_kind: "delete_orphaned_storage",
      dry_run: true,
      matched_count: 1,
      deleted_count: 0,
      skipped_count: 0,
      failed_count: 0,
      total_size_bytes: buildByteSize(100),
      items: [],
    };
    const confirmResult: AdminMediaOperationResponse = {
      ...dryRunResult,
      operation_id: buildOperationId(),
      dry_run: false,
      deleted_count: 1,
    };
    mutateAsync.mockResolvedValueOnce(dryRunResult).mockResolvedValueOnce(confirmResult);
    render(<AdminMediaOrphansPage />);

    await user.click(screen.getByRole("checkbox", { name: "Select orphan" }));
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeEnabled();
    await user.click(screen.getByRole("button", { name: "Load more" }));
    await waitFor(() => expect(mockUseAdminMediaOrphans).toHaveBeenLastCalledWith({ cursor: "next-page-cursor" }));
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: "Select all orphans" }));
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeEnabled();
    await user.click(screen.getByRole("checkbox", { name: "Select all orphans" }));
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: "Select all orphans" }));
    await user.click(screen.getByRole("button", { name: "Delete selected" }));
    await user.click(screen.getByRole("button", { name: "Dry run" }));
    expect(mutateAsync).toHaveBeenCalledWith({
      dry_run: true,
      orphan_candidate_ids: [orphanId],
      cursor: "next-page-cursor",
    });

    await user.type(screen.getByLabelText("Reason"), "remove stale object");
    await user.click(screen.getByRole("button", { name: "Delete orphans" }));
    expect(mutateAsync).toHaveBeenLastCalledWith({
      dry_run: false,
      reason: "remove stale object",
      orphan_candidate_ids: [orphanId],
      cursor: "next-page-cursor",
    });
  });
});

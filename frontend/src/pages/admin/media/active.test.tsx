import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import * as useAdminMediaAssetsModule from "@/features/admin-media/hooks/useAdminMediaAssets";
import { buildByteSize, buildMediaAssetId, buildOperationId, buildUserId } from "@/test/utils/semantic-type-builders";
import { createMockMutationResult, createMockQuerySuccess, render } from "@/test/utils/test-utils";
import type {
  AdminMediaAssetItem,
  AdminMediaAssetListResponse,
  AdminMediaAssetOperationRequest,
  AdminMediaOperationResponse,
  HttpValidationError,
} from "@/types/api/types.gen";
import { AdminMediaActivePage } from "./active";

vi.mock("@/features/admin-media/hooks/useAdminMediaAssets", () => ({
  useAdminMediaAssets: vi.fn(),
  useDeleteAdminMediaAssets: vi.fn(),
  useRetryAdminMediaDeletingAssets: vi.fn(),
}));

const assetId = buildMediaAssetId();
const secondAssetId = buildMediaAssetId("00000000-0000-4000-8000-000000000017");
const asset: AdminMediaAssetItem = {
  media_asset_id: assetId,
  owner_user_id: buildUserId(),
  state: "persistent",
  purpose: "vision",
  reference_status: "unreferenced",
  original_filename: "photo.png",
  source_size_bytes: buildByteSize(100),
  stored_size_bytes: buildByteSize(100),
  variants_count: 1,
  referenced_session_count: 0,
  created_at: "2026-01-01T00:00:00Z",
  expires_at: null,
  unreferenced_since: "2026-01-01T00:00:00Z",
  cleanup_status: "waiting",
  cleanup_eligible_at: "2026-01-08T00:00:00Z",
  cleanup_retry_at: null,
};
const secondAsset: AdminMediaAssetItem = {
  ...asset,
  media_asset_id: secondAssetId,
  owner_user_id: buildUserId("00000000-0000-4000-8000-000000000004"),
  original_filename: "second.png",
  unreferenced_since: null,
  cleanup_status: "not_scheduled",
  cleanup_eligible_at: null,
};

const listResponse: AdminMediaAssetListResponse = { items: [asset, secondAsset], next_cursor: null };

describe("AdminMediaActivePage", () => {
  const mockUseAdminMediaAssets = vi.mocked(useAdminMediaAssetsModule.useAdminMediaAssets);
  const mockUseDeleteAdminMediaAssets = vi.mocked(useAdminMediaAssetsModule.useDeleteAdminMediaAssets);
  const mockUseRetryAdminMediaDeletingAssets = vi.mocked(useAdminMediaAssetsModule.useRetryAdminMediaDeletingAssets);
  const mutateAsync = vi.fn();

  beforeEach(() => {
    vi.clearAllMocks();
    mockUseAdminMediaAssets.mockReturnValue(createMockQuerySuccess(listResponse));
    mockUseDeleteAdminMediaAssets.mockReturnValue(
      createMockMutationResult<
        AdminMediaOperationResponse | undefined,
        HttpValidationError,
        AdminMediaAssetOperationRequest
      >({
        mutateAsync,
        isPending: false,
      }),
    );
    mockUseRetryAdminMediaDeletingAssets.mockReturnValue(
      createMockMutationResult<
        AdminMediaOperationResponse | undefined,
        HttpValidationError,
        AdminMediaAssetOperationRequest
      >({
        mutateAsync: vi.fn(),
        isPending: false,
      }),
    );
  });

  it("renders asset rows", () => {
    render(<AdminMediaActivePage />);

    expect(screen.getByText("photo.png")).toBeInTheDocument();
    expect(screen.getByText(asset.owner_user_id)).toBeInTheDocument();
  });

  it("renders cleanup status, unreferenced-since, and eligible/retry timestamp columns", () => {
    render(<AdminMediaActivePage />);

    expect(screen.getByText("Waiting")).toBeInTheDocument();
    expect(screen.getByText("Not scheduled")).toBeInTheDocument();
    expect(screen.getAllByText("-").length).toBeGreaterThan(0);
  });

  it("re-queries with the selected cleanup status filter", async () => {
    const user = userEvent.setup();
    render(<AdminMediaActivePage />);

    await user.click(screen.getByRole("combobox", { name: "Cleanup status" }));
    await user.click(screen.getByRole("option", { name: "Eligible" }));

    await waitFor(() => {
      const lastCall = mockUseAdminMediaAssets.mock.calls.at(-1);
      expect(lastCall?.[0]).toMatchObject({ cleanupStatus: "eligible" });
    });
  });

  it("disables bulk actions until a row is selected", async () => {
    const user = userEvent.setup();
    render(<AdminMediaActivePage />);

    expect(screen.getByRole("button", { name: "Delete selected" })).toBeDisabled();

    await user.click(screen.getByText("photo.png"));
    expect(screen.getByRole("button", { name: "Delete selected" })).toBeEnabled();
  });

  it("opens the confirm dialog with the selected asset and requires a reason before confirming", async () => {
    const user = userEvent.setup();
    mutateAsync.mockResolvedValue({
      operation_id: buildOperationId(),
      operation_kind: "delete_assets",
      dry_run: false,
      matched_count: 1,
      deleted_count: 1,
      skipped_count: 0,
      failed_count: 0,
      total_size_bytes: buildByteSize(100),
      items: [],
    });
    render(<AdminMediaActivePage />);

    await user.click(screen.getAllByRole("checkbox", { name: "Select asset" })[0]);
    await user.click(screen.getByRole("button", { name: "Delete selected" }));

    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    const confirmButton = screen.getByRole("button", { name: "Delete assets" });
    expect(confirmButton).toBeDisabled();

    await user.type(screen.getByLabelText("Reason"), "cleanup");
    await user.click(confirmButton);

    expect(mutateAsync).toHaveBeenCalledWith({
      dry_run: false,
      reason: "cleanup",
      media_asset_ids: [assetId],
    });
  });

  it("runs a dry run for the selected assets and clears selection after confirming", async () => {
    const user = userEvent.setup();
    mutateAsync
      .mockResolvedValueOnce({
        operation_id: buildOperationId(),
        operation_kind: "delete_assets",
        dry_run: true,
        matched_count: 2,
        deleted_count: 0,
        skipped_count: 0,
        failed_count: 0,
        total_size_bytes: buildByteSize(200),
        items: [],
      })
      .mockResolvedValueOnce({
        operation_id: buildOperationId(),
        operation_kind: "delete_assets",
        dry_run: false,
        matched_count: 2,
        deleted_count: 2,
        skipped_count: 0,
        failed_count: 0,
        total_size_bytes: buildByteSize(200),
        items: [],
      });
    render(<AdminMediaActivePage />);

    await user.click(screen.getByRole("checkbox", { name: "Select all assets" }));
    await user.click(screen.getByRole("button", { name: "Delete selected" }));
    await user.click(screen.getByRole("button", { name: "Dry run" }));

    expect(mutateAsync).toHaveBeenCalledWith({
      dry_run: true,
      media_asset_ids: [assetId, secondAssetId],
    });

    await user.type(screen.getByLabelText("Reason"), "bulk cleanup");
    await user.click(screen.getByRole("button", { name: "Delete assets" }));

    await waitFor(() => expect(screen.getByRole("button", { name: "Delete selected" })).toBeDisabled());
    expect(mutateAsync).toHaveBeenLastCalledWith({
      dry_run: false,
      reason: "bulk cleanup",
      media_asset_ids: [assetId, secondAssetId],
    });
  });

  it("sends selected assets to retry deleting and toggles select all back off", async () => {
    const user = userEvent.setup();
    const retryMutateAsync = vi.fn().mockResolvedValue({
      operation_id: buildOperationId(),
      operation_kind: "retry_deleting",
      dry_run: true,
      matched_count: 2,
      deleted_count: 0,
      skipped_count: 0,
      failed_count: 0,
      total_size_bytes: buildByteSize(200),
      items: [],
    });
    mockUseRetryAdminMediaDeletingAssets.mockReturnValue(
      createMockMutationResult<
        AdminMediaOperationResponse | undefined,
        HttpValidationError,
        AdminMediaAssetOperationRequest
      >({
        mutateAsync: retryMutateAsync,
        isPending: false,
      }),
    );
    render(<AdminMediaActivePage />);

    await user.click(screen.getByRole("checkbox", { name: "Select all assets" }));
    expect(screen.getByRole("button", { name: "Retry deleting" })).toBeEnabled();

    await user.click(screen.getByRole("checkbox", { name: "Select all assets" }));
    expect(screen.getByRole("button", { name: "Retry deleting" })).toBeDisabled();

    await user.click(screen.getByRole("checkbox", { name: "Select all assets" }));
    await user.click(screen.getByRole("button", { name: "Retry deleting" }));
    await user.click(screen.getByRole("button", { name: "Dry run" }));

    expect(retryMutateAsync).toHaveBeenCalledWith({
      dry_run: true,
      media_asset_ids: [assetId, secondAssetId],
    });
  });
});

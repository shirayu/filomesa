import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { buildByteSize, buildMediaAssetId, buildOperationId } from "@/test/utils/semantic-type-builders";
import { render } from "@/test/utils/test-utils";
import type { AdminMediaOperationResponse } from "@/types/api/types.gen";
import type { AdminMediaConfirmAction } from "../types/adminMediaActions";
import { AdminMediaConfirmDialog } from "./AdminMediaConfirmDialog";

const dryRunResult: AdminMediaOperationResponse = {
  operation_id: buildOperationId(),
  operation_kind: "delete_assets",
  dry_run: true,
  matched_count: 1,
  deleted_count: 0,
  skipped_count: 0,
  failed_count: 0,
  total_size_bytes: buildByteSize(100),
  items: [{ status: "would_delete", media_asset_id: buildMediaAssetId(), message: null }],
};

function renderDialog(
  action: AdminMediaConfirmAction | null,
  overrides: Partial<{
    onOpenChange: (open: boolean) => void;
    onDryRun: () => void | Promise<void>;
    onConfirm: (reason: string) => void | Promise<void>;
    dryRunResult: AdminMediaOperationResponse | null;
    isDryRunPending: boolean;
    isConfirmPending: boolean;
  }> = {},
) {
  const onOpenChange = overrides.onOpenChange ?? vi.fn();
  const onDryRun = overrides.onDryRun ?? vi.fn();
  const onConfirm = overrides.onConfirm ?? vi.fn();

  render(
    <AdminMediaConfirmDialog
      action={action}
      onOpenChange={onOpenChange}
      onDryRun={onDryRun}
      onConfirm={onConfirm}
      dryRunResult={overrides.dryRunResult ?? null}
      isDryRunPending={overrides.isDryRunPending ?? false}
      isConfirmPending={overrides.isConfirmPending ?? false}
    />,
  );

  return { onOpenChange, onDryRun, onConfirm };
}

describe("AdminMediaConfirmDialog", () => {
  it("disables the confirm action until a reason is entered for delete actions", async () => {
    const user = userEvent.setup();
    const { onConfirm } = renderDialog({ kind: "deleteAssets", items: [] });

    const confirmButton = screen.getByRole("button", { name: "Delete assets" });
    expect(confirmButton).toBeDisabled();

    await user.type(screen.getByLabelText("Reason"), "cleaning up test data");
    await waitFor(() => expect(confirmButton).toBeEnabled());

    await user.click(confirmButton);
    expect(onConfirm).toHaveBeenCalledWith("cleaning up test data");
  });

  it("requires a reason for running a scan and hides the dry-run action", async () => {
    const user = userEvent.setup();
    const { onConfirm } = renderDialog({ kind: "runScan" });

    const confirmButton = screen.getByRole("button", { name: "Run scan" });
    expect(confirmButton).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Dry run" })).not.toBeInTheDocument();

    await user.type(screen.getByLabelText("Reason"), "routine integrity scan");
    await waitFor(() => expect(confirmButton).toBeEnabled());
    await user.click(confirmButton);

    expect(onConfirm).toHaveBeenCalledWith("routine integrity scan");
  });

  it("hides the dry-run action for running a scan", () => {
    renderDialog({ kind: "runScan" });

    expect(screen.queryByRole("button", { name: "Dry run" })).not.toBeInTheDocument();
  });

  it("invokes onDryRun and renders the dry-run result summary", async () => {
    const user = userEvent.setup();
    const { onDryRun } = renderDialog({ kind: "deleteAssets", items: [] }, { dryRunResult });

    await user.click(screen.getByRole("button", { name: "Dry run" }));
    expect(onDryRun).toHaveBeenCalledTimes(1);
    expect(screen.getByText("Dry run result")).toBeInTheDocument();
    expect(screen.getByText("would_delete")).toBeInTheDocument();
  });

  it("consumes a rejection after the mutation owner has reported it", async () => {
    const user = userEvent.setup();
    const onConfirm = vi.fn().mockRejectedValue(new Error("already reported"));
    renderDialog({ kind: "runScan" }, { onConfirm });

    await user.type(screen.getByLabelText("Reason"), "routine integrity scan");
    await user.click(screen.getByRole("button", { name: "Run scan" }));

    await waitFor(() => expect(onConfirm).toHaveBeenCalledOnce());
  });
});

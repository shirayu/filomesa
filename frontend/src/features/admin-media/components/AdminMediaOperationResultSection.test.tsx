import { describe, expect, it } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import {
  buildByteSize,
  buildMediaAssetId,
  buildOperationId,
  buildOrphanCandidateId,
} from "@/test/utils/semantic-type-builders";
import { render, screen } from "@/test/utils/test-utils";
import type { AdminMediaOperationResponse } from "@/types/api/types.gen";
import { AdminMediaOperationResultSection } from "./AdminMediaOperationResultSection";

const result = (overrides: Partial<AdminMediaOperationResponse> = {}): AdminMediaOperationResponse => ({
  operation_id: buildOperationId(),
  operation_kind: "delete_assets",
  dry_run: false,
  matched_count: 3,
  deleted_count: 1,
  skipped_count: 1,
  failed_count: 1,
  total_size_bytes: buildByteSize(1536),
  items: [
    { status: "deleted", media_asset_id: buildMediaAssetId(), message: "deleted active asset" },
    { status: "would_skip", orphan_candidate_id: buildOrphanCandidateId(), message: null },
    createInvalidPayload<AdminMediaOperationResponse["items"][number]>({
      status: "unexpected_status",
      message: "preserved unknown status",
    }),
  ],
  ...overrides,
});

describe("AdminMediaOperationResultSection", () => {
  it("renders executed operation totals and item fallbacks", () => {
    render(<AdminMediaOperationResultSection result={result()} />);

    expect(screen.getByText("Operation result")).toBeInTheDocument();
    expect(screen.getByText("Matched: 3")).toBeInTheDocument();
    expect(screen.getByText("Deleted: 1")).toBeInTheDocument();
    expect(screen.getByText("Skipped: 1")).toBeInTheDocument();
    expect(screen.getByText("Failed: 1")).toBeInTheDocument();
    expect(screen.getByText("Total size: 1.5 KiB")).toBeInTheDocument();
    expect(screen.getByText("deleted")).toBeInTheDocument();
    expect(screen.getByText("would_skip")).toBeInTheDocument();
    expect(screen.getByText("unexpected_status")).toBeInTheDocument();
    expect(screen.getByText("-")).toBeInTheDocument();
  });

  it("renders dry-run result titles separately from executed results", () => {
    render(<AdminMediaOperationResultSection result={result({ dry_run: true })} />);

    expect(screen.getByText("Dry run result")).toBeInTheDocument();
    expect(screen.queryByText("Operation result")).not.toBeInTheDocument();
  });
});

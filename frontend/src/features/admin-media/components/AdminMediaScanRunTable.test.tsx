import { describe, expect, it } from "vitest";
import { buildScanRunId, buildUserId } from "@/test/utils/semantic-type-builders";
import { render, screen } from "@/test/utils/test-utils";
import type { AdminMediaScanRunResponse } from "@/types/api/types.gen";
import { AdminMediaScanRunTable } from "./AdminMediaScanRunTable";

const run = (overrides: Partial<AdminMediaScanRunResponse> = {}): AdminMediaScanRunResponse => ({
  scan_run_id: buildScanRunId(),
  actor_user_id: buildUserId(),
  status: "completed",
  criteria: {},
  summary: {
    scanned_count: 10,
    orphaned_storage_count: 2,
    missing_storage_count: 1,
    pending_count: 0,
    pages_scanned: 1,
    truncated: false,
  },
  error_message: null,
  created_at: "2026-01-01T00:00:00Z",
  started_at: "2026-01-01T00:00:01Z",
  completed_at: "2026-01-01T00:00:02Z",
  ...overrides,
});

describe("AdminMediaScanRunTable", () => {
  const formatDisplay = (value: string) => `formatted:${value}`;

  it("prioritizes loading, error, and empty states before rendering rows", () => {
    const { rerender } = render(
      <AdminMediaScanRunTable items={[run()]} isLoading error={new Error("boom")} formatDisplay={formatDisplay} />,
    );
    expect(document.querySelector(".animate-spin")).toBeInTheDocument();
    expect(screen.queryByText("Failed to load scan runs")).not.toBeInTheDocument();

    rerender(
      <AdminMediaScanRunTable
        items={[run()]}
        isLoading={false}
        error={new Error("boom")}
        formatDisplay={formatDisplay}
      />,
    );
    expect(screen.getByText("Failed to load scan runs")).toBeInTheDocument();
    expect(screen.queryByText("completed")).not.toBeInTheDocument();

    rerender(<AdminMediaScanRunTable items={[]} isLoading={false} error={null} formatDisplay={formatDisplay} />);
    expect(screen.getByText("No scan runs found")).toBeInTheDocument();
  });

  it("renders summary, error, and pending scan rows with formatted timestamps", () => {
    render(
      <AdminMediaScanRunTable
        items={[
          run(),
          run({
            scan_run_id: buildScanRunId("00000000-0000-4000-8000-000000000011"),
            status: "failed",
            summary: null,
            error_message: "storage backend unavailable",
            completed_at: "2026-01-01T00:10:00Z",
          }),
          run({
            scan_run_id: buildScanRunId("00000000-0000-4000-8000-000000000012"),
            status: "running",
            summary: null,
            error_message: null,
            completed_at: null,
          }),
        ]}
        isLoading={false}
        error={null}
        formatDisplay={formatDisplay}
      />,
    );

    expect(screen.getByText("scanned 10, orphaned 2, missing 1")).toBeInTheDocument();
    expect(screen.getByText("storage backend unavailable")).toBeInTheDocument();
    expect(screen.getByText("running")).toBeInTheDocument();
    expect(screen.getAllByText("formatted:2026-01-01T00:00:00Z")).toHaveLength(3);
    expect(screen.getByText("formatted:2026-01-01T00:10:00Z")).toBeInTheDocument();
    expect(screen.getAllByText("-")).toHaveLength(2);
    expect(screen.getByRole("table").parentElement?.parentElement).toHaveClass("border", "border-border");
  });
});

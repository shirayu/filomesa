import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@/test/utils/test-utils";
import { parseExportJobId } from "@/types/semantic-types.gen";
import { ExportsPage } from "./exports";

const { mockUseExportJobs, mockNotify, mockNavigate } = vi.hoisted(() => ({
  mockUseExportJobs: vi.fn(),
  mockNotify: vi.fn(),
  mockNavigate: vi.fn(),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/usePageTitle", () => ({ usePageTitle: vi.fn() }));
vi.mock("@/lib/datetime", () => ({ useDateTime: () => ({ formatDisplay: (value: string) => value }) }));
vi.mock("@/hooks/useNotifications", () => ({
  useNotificationActions: () => ({ notify: mockNotify }),
}));
vi.mock("@/features/chat/export-all/useExportJobs", () => ({
  isActiveExportStatus: (status: string) => ["pending", "running", "cancel_requested"].includes(status),
  useExportJobs: (...args: unknown[]) => mockUseExportJobs(...args),
}));
vi.mock("react-router", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react-router")>();
  return { ...actual, useNavigate: () => mockNavigate };
});

const job = (status: "pending" | "running" | "cancel_requested" | "cancelled" | "done" | "failed") => ({
  job_id: parseExportJobId(
    `00000000-0000-4000-8000-${status === "done" ? "000000000002" : status === "cancelled" ? "000000000003" : "000000000001"}`,
  ),
  status,
  created_at: "2026-09-23T00:00:00Z",
  completed_at: status === "done" ? "2026-09-23T00:01:00Z" : null,
  expires_at: new Date(Date.now() + 60_000).toISOString(),
  error: status === "done" ? null : null,
});

const buildHookResult = (jobs = [job("running"), job("done")]) => ({
  jobs,
  isLoading: false,
  isFetching: false,
  error: null,
  refetch: vi.fn(),
  create: vi.fn().mockResolvedValue({}),
  cancel: vi.fn().mockResolvedValue({}),
  remove: vi.fn().mockResolvedValue(undefined),
  download: vi.fn().mockResolvedValue(undefined),
  isCreating: false,
  cancellingJobId: null,
  deletingJobId: null,
});

describe("ExportsPage", () => {
  beforeEach(() => {
    mockUseExportJobs.mockReset();
    mockNotify.mockReset();
    mockNavigate.mockReset();
  });

  it("restores persisted jobs and exposes download for a completed archive", async () => {
    const hook = buildHookResult();
    mockUseExportJobs.mockReturnValue(hook);
    const user = userEvent.setup();

    render(<ExportsPage />);

    expect(screen.getAllByTestId("export-job-row")).toHaveLength(2);
    await user.click(
      within(screen.getAllByTestId("export-job-row")[1]).getByRole("button", { name: "exports.download" }),
    );

    expect(hook.download).toHaveBeenCalledWith(parseExportJobId("00000000-0000-4000-8000-000000000002"));
    expect(mockNotify).toHaveBeenCalledWith(expect.objectContaining({ message: "exports.downloaded" }));
  });

  it("confirms cancellation and keeps terminal actions separate from active polling rows", async () => {
    const hook = buildHookResult([job("running"), job("cancelled")]);
    mockUseExportJobs.mockReturnValue(hook);
    const user = userEvent.setup();

    render(<ExportsPage />);
    await user.click(
      within(screen.getAllByTestId("export-job-row")[0]).getByRole("button", { name: "exports.cancel" }),
    );
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    expect(hook.cancel).toHaveBeenCalledWith(parseExportJobId("00000000-0000-4000-8000-000000000001"));
    expect(
      within(screen.getAllByTestId("export-job-row")[1]).getByRole("button", { name: "exports.delete" }),
    ).toBeInTheDocument();
    expect(mockNotify).toHaveBeenCalledWith(expect.objectContaining({ message: "exports.cancelRequested" }));
  });

  it("notifies when creating an export fails without refetching the job list", async () => {
    const hook = buildHookResult();
    hook.create.mockRejectedValue(new Error("create failed"));
    mockUseExportJobs.mockReturnValue(hook);
    const user = userEvent.setup();

    render(<ExportsPage />);
    await user.click(screen.getByRole("button", { name: "exports.exportAll" }));

    await waitFor(() => {
      expect(mockNotify).toHaveBeenCalledWith(
        expect.objectContaining({
          kind: "user-message",
          level: "error",
          source: "chat",
          message: "exports.createError",
        }),
      );
    });
    expect(hook.refetch).not.toHaveBeenCalled();
  });

  it("notifies and refetches when downloading an export fails", async () => {
    const hook = buildHookResult();
    hook.download.mockRejectedValue(new Error("download failed"));
    mockUseExportJobs.mockReturnValue(hook);
    const user = userEvent.setup();

    render(<ExportsPage />);
    await user.click(
      within(screen.getAllByTestId("export-job-row")[1]).getByRole("button", { name: "exports.download" }),
    );

    await waitFor(() => {
      expect(mockNotify).toHaveBeenCalledWith(
        expect.objectContaining({
          kind: "user-message",
          level: "error",
          source: "chat",
          message: "exports.downloadError",
        }),
      );
      expect(hook.refetch).toHaveBeenCalledTimes(1);
    });
  });

  it("keeps the cancellation confirmation open after failure and closes after a successful retry", async () => {
    const hook = buildHookResult([job("running"), job("cancelled")]);
    hook.cancel.mockRejectedValueOnce(new Error("cancel failed")).mockResolvedValueOnce({});
    mockUseExportJobs.mockReturnValue(hook);
    const user = userEvent.setup();

    render(<ExportsPage />);
    await user.click(
      within(screen.getAllByTestId("export-job-row")[0]).getByRole("button", { name: "exports.cancel" }),
    );
    const primaryAction = screen.getByTestId("intent-alert-dialog-primary-action");
    await user.click(primaryAction);

    await waitFor(() => {
      expect(mockNotify).toHaveBeenCalledWith(
        expect.objectContaining({
          kind: "user-message",
          level: "error",
          source: "chat",
          message: "exports.cancelError",
        }),
      );
      expect(hook.refetch).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(hook.cancel).toHaveBeenCalledTimes(1);

    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(hook.cancel).toHaveBeenCalledTimes(2);
    expect(mockNotify).toHaveBeenCalledWith(expect.objectContaining({ message: "exports.cancelRequested" }));
  });

  it("keeps the deletion confirmation open after failure and closes after a successful retry", async () => {
    const hook = buildHookResult([job("running"), job("done")]);
    hook.remove.mockRejectedValueOnce(new Error("delete failed")).mockResolvedValueOnce(undefined);
    mockUseExportJobs.mockReturnValue(hook);
    const user = userEvent.setup();

    render(<ExportsPage />);
    await user.click(
      within(screen.getAllByTestId("export-job-row")[1]).getByRole("button", { name: "exports.delete" }),
    );
    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    await waitFor(() => {
      expect(mockNotify).toHaveBeenCalledWith(
        expect.objectContaining({
          kind: "user-message",
          level: "error",
          source: "chat",
          message: "exports.deleteError",
        }),
      );
      expect(hook.refetch).toHaveBeenCalledTimes(1);
    });
    expect(screen.getByRole("alertdialog")).toBeInTheDocument();
    expect(hook.remove).toHaveBeenCalledTimes(1);

    await user.click(screen.getByTestId("intent-alert-dialog-primary-action"));

    await waitFor(() => expect(screen.queryByRole("alertdialog")).not.toBeInTheDocument());
    expect(hook.remove).toHaveBeenCalledTimes(2);
    expect(mockNotify).toHaveBeenCalledWith(expect.objectContaining({ message: "exports.deleted" }));
  });
});

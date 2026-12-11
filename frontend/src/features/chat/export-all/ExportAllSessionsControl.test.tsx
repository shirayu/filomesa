import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@/test/utils/test-utils";
import { ExportAllSessionsControl } from "./ExportAllSessionsControl";

const { mockNotify, mockUseExportAllSessionsJob } = vi.hoisted(() => ({
  mockNotify: vi.fn(),
  mockUseExportAllSessionsJob: vi.fn(),
}));

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({ t: (key: string) => key }),
}));
vi.mock("@/hooks/useNotifications", () => ({ useNotificationActions: () => ({ notify: mockNotify }) }));
vi.mock("./useExportAllSessionsJob", () => ({ useExportAllSessionsJob: mockUseExportAllSessionsJob }));

const createHookResult = (overrides: Record<string, unknown> = {}) => ({
  jobId: null,
  status: null,
  phase: "idle",
  start: vi.fn().mockResolvedValue(null),
  download: vi.fn().mockResolvedValue(undefined),
  retryPolling: vi.fn().mockResolvedValue(undefined),
  startError: null,
  pollingError: null,
  isStarting: false,
  isBusy: false,
  canDownload: false,
  ...overrides,
});

describe("ExportAllSessionsControl", () => {
  it("shows a separate all-sessions action and progress while the job runs", () => {
    mockUseExportAllSessionsJob.mockReturnValue(createHookResult({ phase: "running", jobId: "job-1", isBusy: true }));
    render(<ExportAllSessionsControl />);

    expect(screen.getByRole("button", { name: "chat.sessions.exportAll" })).toBeDisabled();
    expect(screen.getByRole("status")).toHaveTextContent("chat.sessions.exportAllProgress");
  });

  it("keeps the download enabled and warns when the archive is partial", async () => {
    const download = vi.fn().mockResolvedValue(undefined);
    mockUseExportAllSessionsJob.mockReturnValue(
      createHookResult({
        phase: "partial",
        jobId: "job-1",
        status: { error: "total_size_limit_reached" },
        canDownload: true,
        download,
      }),
    );
    const user = userEvent.setup();
    render(<ExportAllSessionsControl />);

    expect(screen.getByRole("alert")).toHaveTextContent("chat.sessions.exportAllPartialWarning");
    await user.click(screen.getByRole("button", { name: "chat.sessions.exportAllDownload" }));
    expect(download).toHaveBeenCalledOnce();
    expect(mockNotify).toHaveBeenCalledWith(
      expect.objectContaining({ level: "success", message: "chat.sessions.exportAllDownloaded" }),
    );
  });
});

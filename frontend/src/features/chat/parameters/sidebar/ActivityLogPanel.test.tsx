import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { ErrorActivityLogEntry } from "@/features/chat/activityLog/types";
import { copyToClipboard } from "@/utils/clipboard";
import { ActivityLogPanel } from "./ActivityLogPanel";

const handleError = vi.fn();
const handleSuccess = vi.fn();

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError,
    handleSuccess,
  }),
}));

vi.mock("@/utils/clipboard", () => ({
  copyToClipboard: vi.fn(),
}));

const makeErrorLog = (id: string, message: string): ErrorActivityLogEntry => ({
  kind: "error",
  id,
  timestamp: `2026-01-01T00:00:0${id.at(-1) ?? "0"}.000Z`,
  source: "stream",
  message,
  errorName: "error.chat.general",
});

describe("ActivityLogPanel", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("shows an empty state and disables clear when no logs exist", () => {
    render(<ActivityLogPanel logs={[]} onClear={vi.fn()} />);

    expect(screen.getByText("chat.parameters.workflows.debug.empty")).toBeInTheDocument();
    expect(screen.getByLabelText("chat.parameters.workflows.debug.clear")).toBeDisabled();
  });

  it("renders logs newest first and calls clear", async () => {
    const user = userEvent.setup();
    const onClear = vi.fn();
    render(
      <ActivityLogPanel
        logs={[makeErrorLog("log-1", "Older failure"), makeErrorLog("log-2", "Newer failure")]}
        onClear={onClear}
      />,
    );

    const messages = screen.getAllByText(/failure/);
    expect(messages[0]).toHaveTextContent("Newer failure");
    expect(messages[1]).toHaveTextContent("Older failure");

    await user.click(screen.getByLabelText("chat.parameters.workflows.debug.clear"));
    expect(onClear).toHaveBeenCalledTimes(1);
  });

  it("copies all logs and reports success", async () => {
    const user = userEvent.setup();
    vi.mocked(copyToClipboard).mockResolvedValue(undefined);
    const logs = [makeErrorLog("log-1", "Copy me")];

    render(<ActivityLogPanel logs={logs} onClear={vi.fn()} />);

    await user.click(screen.getByLabelText("chat.parameters.workflows.debug.copyAll"));

    expect(copyToClipboard).toHaveBeenCalledWith(JSON.stringify(logs, null, 2));
    expect(handleSuccess).toHaveBeenCalledWith("chat.parameters.workflows.debug.copied");
  });

  it("copies client validation safe fields without unrelated context", async () => {
    const user = userEvent.setup();
    vi.mocked(copyToClipboard).mockResolvedValue(undefined);
    const log: ErrorActivityLogEntry = {
      ...makeErrorLog("log-1", "The chat request has invalid settings."),
      source: "client",
      clientErrorCode: "error.client.chatRequestValidation",
      safeDetail: "'chat_template_kwargs.custom_option': invalid provider option",
      context: { credential: "sentinel-credential" },
    };

    render(<ActivityLogPanel logs={[log]} onClear={vi.fn()} />);
    await user.click(screen.getByLabelText("chat.parameters.workflows.debug.copyAll"));

    const copied = vi.mocked(copyToClipboard).mock.calls[0]?.[0] ?? "";
    expect(copied).toContain("chatRequestValidation");
    expect(copied).toContain("chat_template_kwargs.custom_option");
    expect(copied).not.toContain("sentinel-credential");
    expect(copied).not.toContain("context");
  });

  it("reports copy-all failures", async () => {
    const user = userEvent.setup();
    const error = new Error("clipboard denied");
    vi.mocked(copyToClipboard).mockRejectedValue(error);

    render(<ActivityLogPanel logs={[makeErrorLog("log-1", "Copy me")]} onClear={vi.fn()} />);

    await user.click(screen.getByLabelText("chat.parameters.workflows.debug.copyAll"));

    expect(handleError).toHaveBeenCalledWith(error, "Failed to copy activity logs");
  });

  it("expands and collapses all multiline fields", async () => {
    const user = userEvent.setup();
    const longMessage = "A".repeat(81);
    render(<ActivityLogPanel logs={[makeErrorLog("log-1", longMessage)]} onClear={vi.fn()} />);

    expect(screen.queryByText(longMessage)).not.toBeInTheDocument();

    await user.click(screen.getByLabelText("chat.parameters.workflows.debug.expandAll"));
    expect(screen.getByText(longMessage)).toBeInTheDocument();

    await user.click(screen.getByLabelText("chat.parameters.workflows.debug.collapseAll"));
    await waitFor(() => {
      expect(screen.queryByText(longMessage)).not.toBeInTheDocument();
    });
  });

  it("opens the expanded dialog with the same logs and controls", async () => {
    const user = userEvent.setup();
    render(<ActivityLogPanel logs={[makeErrorLog("log-1", "Dialog failure")]} onClear={vi.fn()} />);

    await user.click(screen.getAllByLabelText("chat.parameters.workflows.debug.expandDialog")[0]);

    expect(screen.getByRole("dialog")).toBeInTheDocument();
    expect(screen.getByText("chat.parameters.workflows.debug.title")).toBeInTheDocument();
    expect(screen.getAllByText("Dialog failure")).toHaveLength(2);
    expect(screen.getAllByLabelText("chat.parameters.workflows.debug.copyAll")).toHaveLength(2);
  });

  describe("copy feedback timer lifecycle", () => {
    afterEach(() => {
      vi.useRealTimers();
    });

    it("leaves no timer when unmounted while the copy is still pending", async () => {
      const { unmount } = render(<ActivityLogPanel logs={[makeErrorLog("log-1", "Copy me")]} onClear={vi.fn()} />);
      const button = screen.getByLabelText("chat.parameters.workflows.debug.copyAll");
      vi.useFakeTimers();
      let resolveCopy: () => void = () => {};
      vi.mocked(copyToClipboard).mockReturnValue(
        new Promise<void>((resolve) => {
          resolveCopy = resolve;
        }),
      );
      fireEvent.click(button);
      unmount();

      await act(async () => {
        resolveCopy();
      });

      expect(vi.getTimerCount()).toBe(0);
    });

    it("clears the feedback timer when unmounted after the copy succeeded", async () => {
      const { unmount } = render(<ActivityLogPanel logs={[makeErrorLog("log-1", "Copy me")]} onClear={vi.fn()} />);
      const button = screen.getByLabelText("chat.parameters.workflows.debug.copyAll");
      vi.useFakeTimers();
      vi.mocked(copyToClipboard).mockResolvedValue(undefined);
      await act(async () => {
        fireEvent.click(button);
      });
      expect(vi.getTimerCount()).toBe(1);

      unmount();

      expect(vi.getTimerCount()).toBe(0);
    });
  });
});

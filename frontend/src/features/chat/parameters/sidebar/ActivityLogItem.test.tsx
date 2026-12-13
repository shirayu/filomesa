import { act, fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type {
  ErrorActivityLogEntry,
  WorkflowActivityLogEntry,
  WorkflowInteractionActivityLogEntry,
} from "@/features/chat/activityLog/types";
import {
  buildSessionId,
  buildWorkflowId,
  buildWorkflowRunId,
  buildWorkflowStepId,
} from "@/test/utils/semantic-type-builders";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import { copyToClipboard } from "@/utils/clipboard";
import { ActivityLogItem } from "./ActivityLogItem";

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string) => key,
  }),
}));

vi.mock("@/hooks/api/useApiErrorHandler", () => ({
  useApiErrorHandler: () => ({
    handleError: vi.fn(),
    handleSuccess: vi.fn(),
  }),
}));

const mockSaveMutate = vi.fn();
const mockUseSaveWorkflowExecutionHistory = vi.fn(() => ({ mutate: mockSaveMutate, isPending: false }));

vi.mock("@/features/chat/execution-history/useWorkflowExecutionHistory.persistence", () => ({
  useSaveWorkflowExecutionHistory: () => mockUseSaveWorkflowExecutionHistory(),
}));

vi.mock("@/utils/clipboard", () => ({
  copyToClipboard: vi.fn(),
}));

const WORKFLOW_ID = buildWorkflowId("00000000-0000-4000-8000-000000000005");
const SESSION_ID = buildSessionId();

const makeWorkflowLog = (overrides: Partial<WorkflowActivityLogEntry> = {}): WorkflowActivityLogEntry => ({
  kind: "workflow",
  id: "workflow-1",
  schema_version: 1,
  timestamp: "2026-01-01T00:00:00.000Z",
  trigger: "before_stream_start",
  event: { foo: "bar" },
  selectedWorkflowIds: [WORKFLOW_ID],
  trace: [
    {
      workflow_id: WORKFLOW_ID,
      run_id: buildWorkflowRunId("run-1"),
      trigger: "test",
      event_id: "event-1",
      retriable: false,
      step_id: buildWorkflowStepId("step-1"),
      step_type: "test",
      status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
    },
  ],
  before: { context: { before: true } },
  after: { context: { after: true } },
  ...overrides,
});

// Deliberately models a legacy/invalid raw event at the test boundary.
const makeWorkflowLogWithRawEvent = (event: unknown): WorkflowActivityLogEntry => {
  const log = makeWorkflowLog();
  Reflect.set(log, "event", event);
  return log;
};

const makeErrorLog = (overrides: Partial<ErrorActivityLogEntry> = {}): ErrorActivityLogEntry => ({
  kind: "error",
  id: "error-1",
  timestamp: "2026-01-01T00:00:00.000Z",
  source: "stream",
  message: "Stream failed",
  errorName: "error.chat.general",
  ...overrides,
});

const makeInteractionLog = (
  overrides: Partial<WorkflowInteractionActivityLogEntry> = {},
): WorkflowInteractionActivityLogEntry => ({
  kind: "workflow_interaction",
  id: "interaction-1",
  schema_version: 1,
  timestamp: "2026-01-01T00:00:00.000Z",
  trigger: "trigger.chat.session_opened",
  event: { chat: { session_id: "session-1" } },
  selectedWorkflowIds: [WORKFLOW_ID],
  trace: [
    {
      workflow_id: WORKFLOW_ID,
      run_id: buildWorkflowRunId("run-1"),
      trigger: "test",
      event_id: "event-1",
      retriable: false,
      step_id: buildWorkflowStepId("step-1"),
      step_type: "test",
      status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
    },
  ],
  interactionStates: [{ workflow_id: WORKFLOW_ID, interactions: [] }],
  ...overrides,
});

describe("ActivityLogItem", () => {
  beforeEach(() => {
    mockSaveMutate.mockClear();
    mockUseSaveWorkflowExecutionHistory.mockReturnValue({ mutate: mockSaveMutate, isPending: false });
  });

  it("renders workflow fields for workflow entries", () => {
    render(<ActivityLogItem log={makeWorkflowLog()} />);

    expect(screen.getByText("schema_version")).toBeInTheDocument();
    expect(screen.getByText("selected_workflows")).toBeInTheDocument();
    expect(screen.getByText("step-1[0]")).toBeInTheDocument();
    expect(screen.getByText("before_stream_start")).toBeInTheDocument();
  });

  it("renders error name and message for error entries", () => {
    render(<ActivityLogItem log={makeErrorLog()} />);

    expect(screen.getByText("errorName")).toBeInTheDocument();
    expect(screen.getByText("error.chat.general")).toBeInTheDocument();
    expect(screen.getByText("message")).toBeInTheDocument();
    expect(screen.getByText("Stream failed")).toBeInTheDocument();
    expect(screen.getByText("source")).toBeInTheDocument();
  });

  it("copies client validation details without unrelated context", async () => {
    const user = userEvent.setup();
    const log = makeErrorLog({
      source: "client",
      message: "The chat request has invalid settings.",
      clientErrorCode: "error.client.chatRequestValidation",
      safeDetail: "'chat_template_kwargs.custom_option': invalid provider option",
      context: { credential: "sentinel-credential" },
    });
    vi.mocked(copyToClipboard).mockResolvedValue(undefined);
    render(<ActivityLogItem log={log} />);

    await user.click(screen.getByLabelText("chat.parameters.workflows.debug.copy"));

    const copied = vi.mocked(copyToClipboard).mock.calls[0]?.[0] ?? "";
    expect(copied).toContain("chatRequestValidation");
    expect(copied).toContain("chat_template_kwargs.custom_option");
    expect(copied).not.toContain("sentinel-credential");
    expect(copied).not.toContain("context");
  });

  it("shows collapsed preview for error entries with message longer than 80 chars", () => {
    const longMessage = "A".repeat(81);
    render(<ActivityLogItem log={makeErrorLog({ message: longMessage })} />);

    expect(screen.getByText(`${"A".repeat(80)}...`)).toBeInTheDocument();
  });

  it("expands to show full message when collapsed block is clicked", async () => {
    const longMessage = "A".repeat(81);
    render(<ActivityLogItem log={makeErrorLog({ message: longMessage })} />);

    const collapsedBlock = screen.getByRole("button", { name: "chat.parameters.workflows.debug.expand" });
    await userEvent.click(collapsedBlock);

    expect(screen.getByText(longMessage)).toBeInTheDocument();
  });

  it("collapses when expanded header is clicked", async () => {
    const longMessage = "A".repeat(81);
    render(<ActivityLogItem log={makeErrorLog({ message: longMessage })} />);

    await userEvent.click(screen.getByRole("button", { name: "chat.parameters.workflows.debug.expand" }));
    expect(screen.getByText(longMessage)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "chat.parameters.workflows.debug.collapse" }));
    expect(screen.queryByText(longMessage)).not.toBeInTheDocument();
  });

  it("shows kind badge for workflow entries", () => {
    render(<ActivityLogItem log={makeWorkflowLog()} />);
    expect(screen.getByText("workflow")).toBeInTheDocument();
  });

  it("shows kind badge for error entries", () => {
    render(<ActivityLogItem log={makeErrorLog()} />);
    expect(screen.getByText("error")).toBeInTheDocument();
  });

  it("renders interaction fields for workflow_interaction entries", () => {
    render(<ActivityLogItem log={makeInteractionLog()} />);
    expect(screen.getByText("workflow_interaction")).toBeInTheDocument();
    expect(screen.getByText("interaction_states")).toBeInTheDocument();
  });

  it("shows HH:MM:SS timestamp", () => {
    render(<ActivityLogItem log={makeErrorLog({ timestamp: "2026-01-01T12:34:56.000Z" })} />);
    const d = new Date("2026-01-01T12:34:56.000Z");
    const expected = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}:${String(d.getSeconds()).padStart(2, "0")}`;
    expect(screen.getByText(expected)).toBeInTheDocument();
  });

  it("applies highlight styling for error entries when requested", () => {
    const { container } = render(<ActivityLogItem log={makeErrorLog()} highlight />);

    expect(container.firstElementChild).toHaveClass("border-destructive/50");
    expect(container.firstElementChild).toHaveAttribute("data-outcome", "fail");
  });

  it("shows collapsed JSON object preview with key hints", () => {
    const log = makeWorkflowLog({ event: { alpha: 1, beta: 2 } });
    render(<ActivityLogItem log={log} />);
    expect(screen.getByText("{ alpha, beta } …")).toBeInTheDocument();
  });

  it("shows collapsed JSON array preview with item count", () => {
    const log = makeWorkflowLogWithRawEvent([1, 2, 3]);
    render(<ActivityLogItem log={log} />);
    expect(screen.getByText("[ 3 items ] …")).toBeInTheDocument();
  });

  describe("dialog", () => {
    it("opens dialog with full timestamp when expand button is clicked", async () => {
      const log = makeErrorLog({ timestamp: "2026-01-01T12:34:56.000Z" });
      render(<ActivityLogItem log={log} />);

      await userEvent.click(screen.getByLabelText("chat.parameters.workflows.debug.expandDialog"));

      const fullTimestamp = new Date("2026-01-01T12:34:56.000Z").toLocaleString();
      expect(screen.getByText(fullTimestamp)).toBeInTheDocument();
    });

    it("shows all fields expanded in dialog", async () => {
      const longMessage = "A".repeat(81);
      const log = makeErrorLog({ message: longMessage });
      render(<ActivityLogItem log={log} />);

      await userEvent.click(screen.getByLabelText("chat.parameters.workflows.debug.expandDialog"));

      // all fields are expanded in dialog, so the full string should be present
      const instances = screen.getAllByText(longMessage);
      expect(instances.length).toBeGreaterThanOrEqual(1);
    });

    it("closes dialog when dismissed", async () => {
      render(<ActivityLogItem log={makeErrorLog()} />);

      await userEvent.click(screen.getByLabelText("chat.parameters.workflows.debug.expandDialog"));
      const fullTimestamp = new Date("2026-01-01T00:00:00.000Z").toLocaleString();
      expect(screen.getByText(fullTimestamp)).toBeInTheDocument();

      await userEvent.keyboard("{Escape}");
      expect(screen.queryByText(fullTimestamp)).not.toBeInTheDocument();
    });
  });

  describe("manual save", () => {
    it("shows the save button for a workflow entry with a persisted session", () => {
      render(<ActivityLogItem log={makeWorkflowLog()} sessionId={SESSION_ID} isTempMode={false} />);
      expect(screen.getByLabelText("chat.parameters.workflows.debug.save")).toBeInTheDocument();
    });

    it("hides the save button in temp mode", () => {
      render(<ActivityLogItem log={makeWorkflowLog()} sessionId={SESSION_ID} isTempMode />);
      expect(screen.queryByLabelText("chat.parameters.workflows.debug.save")).not.toBeInTheDocument();
    });

    it("hides the save button when there is no persisted session", () => {
      render(<ActivityLogItem log={makeWorkflowLog()} sessionId={null} isTempMode={false} />);
      expect(screen.queryByLabelText("chat.parameters.workflows.debug.save")).not.toBeInTheDocument();
    });

    it("hides the save button for error entries", () => {
      render(<ActivityLogItem log={makeErrorLog()} sessionId={SESSION_ID} isTempMode={false} />);
      expect(screen.queryByLabelText("chat.parameters.workflows.debug.save")).not.toBeInTheDocument();
    });

    it("hides the save button for a workflow entry with an empty trace", () => {
      render(<ActivityLogItem log={makeWorkflowLog({ trace: [] })} sessionId={SESSION_ID} isTempMode={false} />);
      expect(screen.queryByLabelText("chat.parameters.workflows.debug.save")).not.toBeInTheDocument();
    });

    it("calls the save mutation with the session id, timestamp, and trace when clicked", async () => {
      const log = makeWorkflowLog();
      render(<ActivityLogItem log={log} sessionId={SESSION_ID} isTempMode={false} />);

      await userEvent.click(screen.getByLabelText("chat.parameters.workflows.debug.save"));

      expect(mockSaveMutate).toHaveBeenCalledWith({
        sessionId: SESSION_ID,
        timestamp: log.timestamp,
        trace: log.trace,
      });
    });

    it("disables the save button while a save is pending", () => {
      mockUseSaveWorkflowExecutionHistory.mockReturnValue({ mutate: mockSaveMutate, isPending: true });
      render(<ActivityLogItem log={makeWorkflowLog()} sessionId={SESSION_ID} isTempMode={false} />);

      expect(screen.getByLabelText("chat.parameters.workflows.debug.save")).toBeDisabled();
    });
  });

  describe("copy feedback timer lifecycle", () => {
    afterEach(() => {
      vi.useRealTimers();
    });

    it("leaves no timer when unmounted while the copy is still pending", async () => {
      const { unmount } = render(<ActivityLogItem log={makeErrorLog()} />);
      const button = screen.getByLabelText("chat.parameters.workflows.debug.copy");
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
      const { unmount } = render(<ActivityLogItem log={makeErrorLog()} />);
      const button = screen.getByLabelText("chat.parameters.workflows.debug.copy");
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

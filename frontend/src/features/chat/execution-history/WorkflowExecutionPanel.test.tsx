import { fireEvent, render, screen } from "@testing-library/react";
import type { ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { WorkflowExecutionLogEntryResponse } from "@/types/api/types.gen";
import { trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { WorkflowExecutionPanel } from "./WorkflowExecutionPanel";

const useWorkflowExecutionHistoryMock = vi.fn();

vi.mock("react-i18next", async (importOriginal) => ({
  ...(await importOriginal<typeof import("react-i18next")>()),
  useTranslation: () => ({
    t: (key: string, options?: Record<string, unknown>) => {
      if (key === "chat.parameters.workflows.execution.count") {
        return `${options?.count ?? 0} executions`;
      }
      if (key === "chat.parameters.workflows.execution.stepsTitle") {
        return `Steps (${options?.count ?? 0})`;
      }
      if (key === "chat.parameters.workflows.execution.stepTitle") {
        return `Step ${options?.index ?? 0}`;
      }
      const translations: Record<string, string> = {
        "chat.parameters.workflows.execution.unsavedOnly": "Saved chats only",
        "chat.parameters.workflows.execution.loading": "Loading execution history...",
        "chat.parameters.workflows.execution.title": "Execution history",
        "chat.parameters.workflows.execution.refresh": "Refresh",
        "chat.parameters.workflows.execution.error": "Failed to load execution history.",
        "chat.parameters.workflows.execution.empty": "No execution history yet.",
        "chat.parameters.workflows.execution.loadMore": "Load more",
        "chat.parameters.workflows.execution.summaryTitle": "Summary",
        "chat.parameters.workflows.execution.noSteps": "No steps recorded.",
        "chat.parameters.workflows.execution.fields.startedAt": "Started",
        "chat.parameters.workflows.execution.fields.executionId": "Execution ID",
        "chat.parameters.workflows.execution.fields.eventId": "Event ID",
        "chat.parameters.workflows.execution.fields.trigger": "Trigger",
        "chat.parameters.workflows.execution.fields.emissionIndex": "Emission",
        "chat.parameters.workflows.execution.fields.endedAt": "Ended",
        "chat.parameters.workflows.execution.fields.errorCode": "Error",
        "chat.parameters.workflows.execution.fields.stepId": "Step ID",
        "chat.parameters.workflows.execution.fields.stepType": "Step type",
        "chat.parameters.workflows.execution.fields.control": "Control",
        "chat.parameters.workflows.execution.status.completed": "Completed",
        "chat.parameters.workflows.execution.status.failed": "Failed",
      };
      return translations[key] ?? key;
    },
  }),
}));

vi.mock("./useWorkflowExecutionHistory", () => ({
  useWorkflowExecutionHistory: (args: unknown) => useWorkflowExecutionHistoryMock(args),
}));

vi.mock("virtua", () => ({
  VList: ({
    children,
    data,
    ...props
  }: {
    children?: (entry: WorkflowExecutionLogEntryResponse, index: number) => ReactNode;
    data?: readonly WorkflowExecutionLogEntryResponse[];
    [key: string]: unknown;
  }) => (
    <div {...props}>
      {typeof children === "function" ? data?.map((entry, index) => children(entry, index)) : children}
    </div>
  ),
}));

const createEntry = (executionId: string, startedAt: string): WorkflowExecutionLogEntryResponse => ({
  execution_record: {
    execution_id: executionId,
    session_id: buildSessionId(),
    run_id: trustedWorkflowRunId(`run-${executionId}`),
    workflow_id: buildWorkflowId(),
    event_id: `event-${executionId}`,
    trigger: "trigger.chat.before_stream_start",
    emission_index: 0,
    status: "completed",
    started_at: startedAt,
    ended_at: "2026-01-01T00:00:10Z",
    error_code: null,
    summary: { ok: true },
  },
  step_records: [],
});

describe("WorkflowExecutionPanel", () => {
  const SESSION_ID = buildSessionId();

  it("shows saved-chat-only message for temp chats", () => {
    useWorkflowExecutionHistoryMock.mockReturnValue({
      entries: [],
      isLoading: false,
      isError: false,
      error: null,
      refetch: vi.fn(),
      isRefetching: false,
      fetchNextPage: vi.fn(),
      isFetchingNextPage: false,
      hasNextPage: false,
    });

    render(<WorkflowExecutionPanel sessionId={null} isTempMode={true} />);

    expect(screen.getByText("Saved chats only")).toBeInTheDocument();
  });

  it("shows loading state", () => {
    useWorkflowExecutionHistoryMock.mockReturnValue({
      entries: [],
      isLoading: true,
      isError: false,
      error: null,
      refetch: vi.fn(),
      isRefetching: false,
      fetchNextPage: vi.fn(),
      isFetchingNextPage: false,
      hasNextPage: false,
    });

    render(<WorkflowExecutionPanel sessionId={SESSION_ID} isTempMode={false} />);

    expect(screen.getByText("Loading execution history...")).toBeInTheDocument();
  });

  it("renders sorted entries and actions", () => {
    const refetch = vi.fn();
    const fetchNextPage = vi.fn();
    useWorkflowExecutionHistoryMock.mockReturnValue({
      entries: [createEntry("older", "2026-01-01T00:00:00Z"), createEntry("newer", "2026-01-02T00:00:00Z")],
      isLoading: false,
      isError: false,
      error: null,
      refetch,
      isRefetching: false,
      fetchNextPage,
      isFetchingNextPage: false,
      hasNextPage: true,
    });

    render(<WorkflowExecutionPanel sessionId={SESSION_ID} isTempMode={false} />);

    expect(screen.getByText("Execution history")).toBeInTheDocument();
    expect(screen.getByText("2 executions")).toBeInTheDocument();
    expect(screen.getAllByText("Completed")).toHaveLength(2);
    expect(screen.getAllByText(buildWorkflowId())[0]).toHaveTextContent(buildWorkflowId());
    expect(screen.getByTestId("workflow-execution-scroll-owner")).toHaveAttribute(
      "data-scroll-owner",
      "workflow-execution",
    );
    expect(screen.getAllByTestId("virtua-workflow-row")).toHaveLength(2);

    fireEvent.click(screen.getByRole("button", { name: "Refresh" }));
    fireEvent.click(screen.getByRole("button", { name: "Load more" }));

    expect(refetch).toHaveBeenCalledTimes(1);
    expect(fetchNextPage).toHaveBeenCalledTimes(1);
  });

  it("keeps execution details open in panel state", () => {
    useWorkflowExecutionHistoryMock.mockReturnValue({
      entries: [createEntry("exec-1", "2026-01-01T00:00:00Z")],
      isLoading: false,
      isError: false,
      error: null,
      refetch: vi.fn(),
      isRefetching: false,
      fetchNextPage: vi.fn(),
      isFetchingNextPage: false,
      hasNextPage: false,
    });

    render(<WorkflowExecutionPanel sessionId={SESSION_ID} isTempMode={false} />);

    const details = screen.getByText("Steps (0)").closest("details");
    expect(details).not.toHaveAttribute("open");

    fireEvent.click(screen.getByText("Steps (0)"));

    expect(details).toHaveAttribute("open");
  });

  it("shows empty state when no entries exist", () => {
    useWorkflowExecutionHistoryMock.mockReturnValue({
      entries: [],
      isLoading: false,
      isError: false,
      error: null,
      refetch: vi.fn(),
      isRefetching: false,
      fetchNextPage: vi.fn(),
      isFetchingNextPage: false,
      hasNextPage: false,
    });

    render(<WorkflowExecutionPanel sessionId={SESSION_ID} isTempMode={false} />);

    expect(screen.getByText("No execution history yet.")).toBeInTheDocument();
  });
});

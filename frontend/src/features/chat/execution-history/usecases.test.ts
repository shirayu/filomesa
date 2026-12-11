import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { listWorkflowExecutionHistory } from "./usecases";

const mockListWorkflowExecutionLogs = vi.fn();

vi.mock("@/types/api/sdk.gen", () => ({
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet: (...args: unknown[]) => mockListWorkflowExecutionLogs(...args),
}));

vi.mock("@/lib/api-client", () => ({
  apiClient: { name: "api-client" },
}));

describe("listWorkflowExecutionHistory", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("returns workflow_execution_history from API response", async () => {
    const history = {
      entries: [
        {
          execution_record: {
            execution_id: "execution-1",
            session_id: buildSessionId(),
            run_id: trustedWorkflowRunId("run-1"),
            workflow_id: buildWorkflowId(),
            event_id: "event-1",
            trigger: "trigger.chat.before_stream_start",
            emission_index: 0,
            status: "completed",
            started_at: "2026-01-01T00:00:00Z",
          },
        },
      ],
      next_cursor: null,
    };
    mockListWorkflowExecutionLogs.mockResolvedValue({ data: history });

    const result = await listWorkflowExecutionHistory({ sessionId: buildSessionId() });

    expect(result).toEqual(history);
    expect(mockListWorkflowExecutionLogs).toHaveBeenCalledWith({
      client: { name: "api-client" },
      query: {
        cursor: undefined,
        limit: undefined,
        status: undefined,
        workflow_id: undefined,
        run_id: undefined,
        session_id: buildSessionId(),
      },
    });
  });

  it("throws when data is undefined", async () => {
    mockListWorkflowExecutionLogs.mockResolvedValue({ data: undefined });

    await expect(listWorkflowExecutionHistory({ sessionId: buildSessionId() })).rejects.toThrow(
      "Failed to fetch workflow execution history",
    );
  });

  it("passes filter arguments to API query", async () => {
    const history = { entries: [], next_cursor: null };
    mockListWorkflowExecutionLogs.mockResolvedValue({ data: history });

    await listWorkflowExecutionHistory({
      sessionId: buildSessionId("00000000-0000-4000-8000-000000000002"),
      cursor: "cursor-abc",
      limit: 10,
      status: "completed",
      workflowId: buildWorkflowId(),
      runId: trustedWorkflowRunId("run-1"),
    });

    expect(mockListWorkflowExecutionLogs).toHaveBeenCalledWith({
      client: { name: "api-client" },
      query: {
        cursor: "cursor-abc",
        limit: 10,
        status: "completed",
        workflow_id: buildWorkflowId(),
        run_id: "run-1",
        session_id: "00000000-0000-4000-8000-000000000002",
      },
    });
  });

  it("forwards the abort signal to the API query", async () => {
    const history = { entries: [], next_cursor: null };
    const signal = new AbortController().signal;
    mockListWorkflowExecutionLogs.mockResolvedValue({ data: history });

    await listWorkflowExecutionHistory({ sessionId: buildSessionId(), signal });

    expect(mockListWorkflowExecutionLogs).toHaveBeenCalledWith(expect.objectContaining({ signal }));
  });
});

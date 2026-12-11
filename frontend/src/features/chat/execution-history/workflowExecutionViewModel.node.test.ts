import { describe, expect, it } from "vitest";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { WorkflowExecutionLogEntryResponse } from "@/types/api/types.gen";
import { trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { sortExecutionEntries } from "./workflowExecutionViewModel";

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
    summary: null,
  },
  step_records: [],
});

describe("sortExecutionEntries", () => {
  it("sorts by started_at desc and execution_id desc for ties", () => {
    const entries = [
      createEntry("exec-2", "2026-01-01T00:00:00Z"),
      createEntry("exec-3", "2026-01-01T00:00:00Z"),
      createEntry("exec-1", "2026-01-02T00:00:00Z"),
    ];

    expect(sortExecutionEntries(entries).map((entry) => entry.execution_record.execution_id)).toEqual([
      "exec-1",
      "exec-3",
      "exec-2",
    ]);
  });
});

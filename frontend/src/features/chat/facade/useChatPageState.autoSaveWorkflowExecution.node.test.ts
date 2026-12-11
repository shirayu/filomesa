import { describe, expect, it } from "vitest";
import type { ActivityLogEntry, WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import { buildSessionId, buildWorkflowId, buildWorkflowRunId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import { autoSaveWorkflowExecutionTarget } from "./useChatPageState.autoSaveWorkflowExecution";

const SESSION_ID = buildSessionId();
const WORKFLOW_ID = buildWorkflowId("workflow-1");
const RUN_ID = buildWorkflowRunId("run-1");

const makeWorkflowEntry = (overrides: Partial<WorkflowActivityLogEntry> = {}): WorkflowActivityLogEntry => ({
  kind: "workflow",
  id: "workflow-1",
  schema_version: 1,
  timestamp: "2026-01-01T00:00:00.000Z",
  trigger: "trigger.chat.stream_finished",
  event: {},
  selectedWorkflowIds: [WORKFLOW_ID],
  trace: [
    {
      workflow_id: WORKFLOW_ID,
      run_id: RUN_ID,
      trigger: "trigger.chat.stream_finished",
      event_id: "event-1",
      retriable: false,
      step_type: "step.set.var",
      status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
    },
  ],
  before: { context: {} },
  after: { context: {} },
  ...overrides,
});

const makeErrorEntry = (): ActivityLogEntry => ({
  kind: "error",
  id: "error-1",
  timestamp: "2026-01-01T00:00:00.000Z",
  source: "stream",
  message: "failed",
  errorName: "error.chat.general",
});

describe("autoSaveWorkflowExecutionTarget", () => {
  it("returns the entry and session id for a workflow entry with a persisted session, non-temp mode, and setting enabled", () => {
    const entry = makeWorkflowEntry();
    expect(
      autoSaveWorkflowExecutionTarget({ entry, isTempMode: false, sessionId: SESSION_ID, autoSaveEnabled: true }),
    ).toEqual({ entry, sessionId: SESSION_ID });
  });

  it("returns null when the setting is disabled", () => {
    expect(
      autoSaveWorkflowExecutionTarget({
        entry: makeWorkflowEntry(),
        isTempMode: false,
        sessionId: SESSION_ID,
        autoSaveEnabled: false,
      }),
    ).toBeNull();
  });

  it("returns null in temp mode even when the setting is enabled", () => {
    expect(
      autoSaveWorkflowExecutionTarget({
        entry: makeWorkflowEntry(),
        isTempMode: true,
        sessionId: SESSION_ID,
        autoSaveEnabled: true,
      }),
    ).toBeNull();
  });

  it("returns null when there is no persisted session", () => {
    expect(
      autoSaveWorkflowExecutionTarget({
        entry: makeWorkflowEntry(),
        isTempMode: false,
        sessionId: null,
        autoSaveEnabled: true,
      }),
    ).toBeNull();
  });

  it("returns null for non-workflow entries", () => {
    expect(
      autoSaveWorkflowExecutionTarget({
        entry: makeErrorEntry(),
        isTempMode: false,
        sessionId: SESSION_ID,
        autoSaveEnabled: true,
      }),
    ).toBeNull();
  });

  it("returns null for a workflow entry with an empty trace", () => {
    expect(
      autoSaveWorkflowExecutionTarget({
        entry: makeWorkflowEntry({ trace: [] }),
        isTempMode: false,
        sessionId: SESSION_ID,
        autoSaveEnabled: true,
      }),
    ).toBeNull();
  });
});

import { describe, expect, it } from "vitest";
import type {
  ErrorActivityLogEntry,
  WorkflowActivityLogEntry,
  WorkflowInteractionActivityLogEntry,
} from "@/features/chat/activityLog/types";
import { buildWorkflowId, buildWorkflowRunId, buildWorkflowStepId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import {
  buildActivityLogFields,
  buildErrorLogFields,
  buildWorkflowDebugFields,
  buildWorkflowInteractionFields,
  getActivityLogEntryOutcome,
  getDebugEntryOutcome,
} from "./activityLogViewModel";

const WORKFLOW_ID_1 = buildWorkflowId("00000000-0000-4000-8000-000000000005");
const WORKFLOW_ID_2 = buildWorkflowId("00000000-0000-4000-8000-000000000006");

const makeWorkflowEntry = (overrides: Partial<WorkflowActivityLogEntry> = {}): WorkflowActivityLogEntry => ({
  kind: "workflow",
  id: "entry-1",
  schema_version: 1,
  timestamp: "2026-01-01T00:00:00.000Z",
  trigger: "before_stream_start",
  event: {},
  selectedWorkflowIds: [WORKFLOW_ID_1],
  trace: [],
  before: { context: {} },
  after: { context: {} },
  ...overrides,
});

const makeErrorEntry = (overrides: Partial<ErrorActivityLogEntry> = {}): ErrorActivityLogEntry => ({
  kind: "error",
  id: "err-1",
  timestamp: "2026-01-01T00:00:00.000Z",
  source: "stream",
  message: "Stream failed",
  errorName: "error.chat.general",
  ...overrides,
});

const makeInteractionEntry = (
  overrides: Partial<WorkflowInteractionActivityLogEntry> = {},
): WorkflowInteractionActivityLogEntry => ({
  kind: "workflow_interaction",
  id: "interaction-1",
  schema_version: 1,
  timestamp: "2026-01-01T00:00:00.000Z",
  trigger: "trigger.chat.session_opened",
  event: { chat: { session_id: "session-1" } },
  selectedWorkflowIds: [WORKFLOW_ID_1],
  trace: [],
  interactionStates: [{ workflow_id: WORKFLOW_ID_1, interactions: [] }],
  ...overrides,
});

describe("getDebugEntryOutcome", () => {
  it("returns 'success' when trace has no errors", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
      ],
    });
    expect(getDebugEntryOutcome(entry)).toBe("success");
  });

  it("returns 'fail' when trace contains ERROR_FAIL", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL,
        },
      ],
    });
    expect(getDebugEntryOutcome(entry)).toBe("fail");
  });

  it("returns 'stopped' when trace contains ERROR_STOP_WORKFLOW", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW,
        },
      ],
    });
    expect(getDebugEntryOutcome(entry)).toBe("stopped");
  });

  it("returns 'stopped' when trace contains ERROR_CONTINUE", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE,
        },
      ],
    });
    expect(getDebugEntryOutcome(entry)).toBe("stopped");
  });

  it("returns 'success' when ERROR_CONTINUE only records a scheduled retry", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE,
          retry_scheduled: true,
        },
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
      ],
    });
    expect(getDebugEntryOutcome(entry)).toBe("success");
  });

  it("returns 'fail' over 'stopped' when both are present", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW,
        },
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL,
        },
      ],
    });
    expect(getDebugEntryOutcome(entry)).toBe("fail");
  });
});

describe("buildWorkflowDebugFields", () => {
  it("includes required metadata fields", () => {
    const entry = makeWorkflowEntry({ selectedWorkflowIds: [WORKFLOW_ID_1] });
    const fields = buildWorkflowDebugFields(entry);
    const labels = fields.map((f) => f.label);
    expect(labels).toContain("schema_version");
    expect(labels).toContain("trigger");
    expect(labels).toContain("selected_workflows");
    expect(labels).toContain("event");
    expect(labels).toContain("before.context");
    expect(labels).toContain("after.context");
  });

  it("formats branded workflow IDs for display", () => {
    const entry = makeWorkflowEntry({ selectedWorkflowIds: [WORKFLOW_ID_1, WORKFLOW_ID_2] });
    const selectedWorkflowsField = buildWorkflowDebugFields(entry).find(
      (field) => field.label === "selected_workflows",
    );

    expect(selectedWorkflowsField?.value).toBe(
      "00000000-0000-4000-8000-000000000005, 00000000-0000-4000-8000-000000000006",
    );
  });

  it("appends trace fields with kind='trace' and traceStatus", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
          step_id: buildWorkflowStepId("s1"),
        },
      ],
    });
    const fields = buildWorkflowDebugFields(entry);
    const traceField = fields.find((f) => f.label === "s1[0]");
    expect(traceField).toBeDefined();
    expect(traceField?.kind).toBe("trace");
    expect(traceField?.traceStatus).toBe(WORKFLOW_STEP_TRACE_STATUS.APPLIED);
  });

  it("uses step_id as trace label and sets traceStatus for error_continue", () => {
    const entry = makeWorkflowEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE,
          step_id: buildWorkflowStepId("run-llm"),
        },
      ],
    });
    const fields = buildWorkflowDebugFields(entry);
    const traceField = fields.find((f) => f.label === "run-llm[0]");
    expect(traceField).toBeDefined();
    expect(traceField?.traceStatus).toBe(WORKFLOW_STEP_TRACE_STATUS.ERROR_CONTINUE);
  });

  it("shows '(none)' when selectedWorkflowIds is empty", () => {
    const entry = makeWorkflowEntry({ selectedWorkflowIds: [] });
    const fields = buildWorkflowDebugFields(entry);
    const swField = fields.find((f) => f.label === "selected_workflows");
    expect(swField?.value).toBe("(none)");
  });
});

describe("buildErrorLogFields", () => {
  it("includes source, errorName, and message fields", () => {
    const entry = makeErrorEntry({ source: "stream", errorName: "error.chat.general", message: "Stream failed" });
    const fields = buildErrorLogFields(entry);
    expect(fields).toEqual([
      { label: "source", value: "stream" },
      { label: "errorName", value: "error.chat.general" },
      { label: "message", value: "Stream failed" },
    ]);
  });

  it("shows localized summary, client code, and only the explicit safe detail", () => {
    const entry = makeErrorEntry({
      source: "client",
      message: "The chat request has invalid settings.",
      clientErrorCode: "error.client.chatRequestValidation",
      safeDetail: "'chat_template_kwargs.custom_option': invalid provider option",
      context: { raw: "sentinel-credential" },
    });

    expect(buildErrorLogFields(entry)).toEqual([
      { label: "source", value: "client" },
      { label: "clientErrorCode", value: "error.client.chatRequestValidation" },
      { label: "message", value: "The chat request has invalid settings." },
      { label: "safeDetail", value: "'chat_template_kwargs.custom_option': invalid provider option" },
    ]);
  });

  it("reflects api source", () => {
    const entry = makeErrorEntry({ source: "api" });
    const fields = buildErrorLogFields(entry);
    expect(fields[0]?.value).toBe("api");
  });

  it("appends context field when context is present", () => {
    const entry = makeErrorEntry({
      context: { status_code: 400, error_type: "invalid_request_error" },
    });
    const fields = buildErrorLogFields(entry);
    const contextField = fields.find((f) => f.label === "context");
    expect(contextField).toBeDefined();
    expect(contextField?.value).toContain("status_code");
    expect(contextField?.value).toContain("400");
  });

  it("omits context field when context is absent", () => {
    const entry = makeErrorEntry({ context: undefined });
    const fields = buildErrorLogFields(entry);
    expect(fields.find((f) => f.label === "context")).toBeUndefined();
  });

  it("omits context field when context is empty object", () => {
    const entry = makeErrorEntry({ context: {} });
    const fields = buildErrorLogFields(entry);
    expect(fields.find((f) => f.label === "context")).toBeUndefined();
  });
});

describe("buildWorkflowInteractionFields", () => {
  it("includes interaction-specific fields", () => {
    const entry = makeInteractionEntry();
    const fields = buildWorkflowInteractionFields(entry);
    const labels = fields.map((f) => f.label);
    expect(labels).toContain("schema_version");
    expect(labels).toContain("trigger");
    expect(labels).toContain("selected_workflows");
    expect(labels).toContain("event");
    expect(labels).toContain("interaction_states");
  });

  it("formats branded workflow IDs for interaction display", () => {
    const entry = makeInteractionEntry({ selectedWorkflowIds: [WORKFLOW_ID_1, WORKFLOW_ID_2] });
    const selectedWorkflowsField = buildWorkflowInteractionFields(entry).find(
      (field) => field.label === "selected_workflows",
    );

    expect(selectedWorkflowsField?.value).toBe(
      "00000000-0000-4000-8000-000000000005, 00000000-0000-4000-8000-000000000006",
    );
  });

  it("appends trace fields with kind='trace' and traceStatus", () => {
    const entry = makeInteractionEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
          step_id: buildWorkflowStepId("s1"),
        },
      ],
    });
    const fields = buildWorkflowInteractionFields(entry);
    const traceField = fields.find((f) => f.label === "s1[0]");
    expect(traceField?.kind).toBe("trace");
    expect(traceField?.traceStatus).toBe(WORKFLOW_STEP_TRACE_STATUS.APPLIED);
  });
});

describe("buildActivityLogFields", () => {
  it("routes workflow_interaction entries to the interaction field builder", () => {
    const fields = buildActivityLogFields(makeInteractionEntry());
    expect(fields.find((field) => field.label === "interaction_states")).toBeDefined();
  });
});

describe("getActivityLogEntryOutcome", () => {
  it("returns outcome for workflow entry with selectedWorkflowIds", () => {
    const entry = makeWorkflowEntry({ selectedWorkflowIds: [WORKFLOW_ID_1], trace: [] });
    expect(getActivityLogEntryOutcome(entry)).toBe("success");
  });

  it("returns null for workflow entry with no selectedWorkflowIds", () => {
    const entry = makeWorkflowEntry({ selectedWorkflowIds: [] });
    expect(getActivityLogEntryOutcome(entry)).toBeNull();
  });

  it("returns 'fail' for error entry", () => {
    const entry = makeErrorEntry();
    expect(getActivityLogEntryOutcome(entry)).toBe("fail");
  });

  it("returns outcome for workflow_interaction entry with selectedWorkflowIds", () => {
    const entry = makeInteractionEntry({
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: buildWorkflowRunId("run-1"),
          trigger: "test",
          event_id: "event-1",
          retriable: false,
          step_type: "test",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
      ],
    });
    expect(getActivityLogEntryOutcome(entry)).toBe("success");
  });
});

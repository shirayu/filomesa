import { describe, expect, it } from "vitest";
import {
  buildSessionId,
  buildWorkflowId,
  buildWorkflowRunId,
  buildWorkflowStepId,
} from "@/test/utils/semantic-type-builders";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import { buildAppendWorkflowExecutionRequests } from "./workflowExecutionRecordMapping";

const SESSION_ID = buildSessionId();
const WORKFLOW_ID_1 = buildWorkflowId("workflow-1");
const WORKFLOW_ID_2 = buildWorkflowId("workflow-2");
const RUN_ID_1 = buildWorkflowRunId("run-1");
const RUN_ID_2 = buildWorkflowRunId("run-2");
const TIMESTAMP = "2026-01-01T00:00:00.000Z";

describe("buildAppendWorkflowExecutionRequests", () => {
  it("builds one request for a single-workflow trace", () => {
    const requests = buildAppendWorkflowExecutionRequests({
      sessionId: SESSION_ID,
      timestamp: TIMESTAMP,
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: RUN_ID_1,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-1",
          retriable: false,
          step_id: buildWorkflowStepId("step-1"),
          step_type: "step.set.var",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
      ],
    });

    expect(requests).toHaveLength(1);
    expect(requests[0].execution_record).toMatchObject({
      session_id: SESSION_ID,
      run_id: RUN_ID_1,
      workflow_id: WORKFLOW_ID_1,
      event_id: "event-1",
      trigger: "trigger.chat.stream_finished",
      emission_index: 0,
      status: "completed",
      started_at: TIMESTAMP,
      ended_at: TIMESTAMP,
      error_code: null,
    });
    expect(requests[0].step_records).toEqual([
      {
        execution_id: requests[0].execution_record.execution_id,
        step_index: 0,
        step_id: buildWorkflowStepId("step-1"),
        step_type: "step.set.var",
        control: "continue",
        started_at: TIMESTAMP,
        ended_at: TIMESTAMP,
        error_code: null,
      },
    ]);
  });

  it("groups a multi-workflow trace into one request per (workflow_id, run_id, event_id, trigger)", () => {
    const requests = buildAppendWorkflowExecutionRequests({
      sessionId: SESSION_ID,
      timestamp: TIMESTAMP,
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: RUN_ID_1,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-1",
          retriable: false,
          step_type: "step.set.var",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
        {
          workflow_id: WORKFLOW_ID_2,
          run_id: RUN_ID_2,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-2",
          retriable: false,
          step_type: "step.notify.user",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
      ],
    });

    expect(requests).toHaveLength(2);
    expect(requests[0].execution_record.workflow_id).toBe(WORKFLOW_ID_1);
    expect(requests[0].execution_record.emission_index).toBe(0);
    expect(requests[1].execution_record.workflow_id).toBe(WORKFLOW_ID_2);
    expect(requests[1].execution_record.emission_index).toBe(1);
  });

  it("marks the execution failed when any step in the group fails and carries the step's error_code", () => {
    const requests = buildAppendWorkflowExecutionRequests({
      sessionId: SESSION_ID,
      timestamp: TIMESTAMP,
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: RUN_ID_1,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-1",
          retriable: false,
          step_type: "step.set.var",
          status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
        },
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: RUN_ID_1,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-1",
          retriable: false,
          step_type: "step.run.llm_task",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_FAIL,
          error_code: "error.validation.fieldInvalid",
        },
      ],
    });

    expect(requests).toHaveLength(1);
    const [failedRequest] = requests;
    expect(failedRequest?.execution_record.status).toBe("failed");
    expect(failedRequest?.execution_record.error_code).toBe("error.validation.fieldInvalid");
    expect(failedRequest?.step_records?.map((record) => record.control)).toEqual(["continue", "fail"]);
  });

  it("marks the execution stopped when a step stops the workflow without a failure", () => {
    const requests = buildAppendWorkflowExecutionRequests({
      sessionId: SESSION_ID,
      timestamp: TIMESTAMP,
      trace: [
        {
          workflow_id: WORKFLOW_ID_1,
          run_id: RUN_ID_1,
          trigger: "trigger.chat.stream_finished",
          event_id: "event-1",
          retriable: false,
          step_type: "step.guard.max_runs",
          status: WORKFLOW_STEP_TRACE_STATUS.ERROR_STOP_WORKFLOW,
        },
      ],
    });

    const [stoppedRequest] = requests;
    expect(stoppedRequest?.execution_record.status).toBe("stopped");
    const [stoppedStepRecord] = stoppedRequest?.step_records ?? [];
    expect(stoppedStepRecord?.control).toBe("stop_workflow");
  });

  it("throws a client-coded error for an unrecognized trigger", () => {
    expect(() =>
      buildAppendWorkflowExecutionRequests({
        sessionId: SESSION_ID,
        timestamp: TIMESTAMP,
        trace: [
          {
            workflow_id: WORKFLOW_ID_1,
            run_id: RUN_ID_1,
            trigger: "trigger.unknown.custom",
            event_id: "event-1",
            retriable: false,
            step_type: "step.set.var",
            status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
          },
        ],
      }),
    ).toThrow();
  });

  it("throws a client-coded error for an unrecognized step type", () => {
    expect(() =>
      buildAppendWorkflowExecutionRequests({
        sessionId: SESSION_ID,
        timestamp: TIMESTAMP,
        trace: [
          {
            workflow_id: WORKFLOW_ID_1,
            run_id: RUN_ID_1,
            trigger: "trigger.chat.stream_finished",
            event_id: "event-1",
            retriable: false,
            step_type: "step.unknown.custom",
            status: WORKFLOW_STEP_TRACE_STATUS.APPLIED,
          },
        ],
      }),
    ).toThrow();
  });

  it("returns no requests for an empty trace", () => {
    const requests = buildAppendWorkflowExecutionRequests({ sessionId: SESSION_ID, timestamp: TIMESTAMP, trace: [] });
    expect(requests).toEqual([]);
  });
});

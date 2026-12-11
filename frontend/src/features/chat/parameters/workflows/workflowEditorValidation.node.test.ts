import { describe, expect, it } from "vitest";
import { buildWorkflowId } from "@/test/utils/semantic-type-builders";
import { WORKFLOW_DEFAULTS, WORKFLOW_STEP_TYPE, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition } from "../../automation/types";
import { validateWorkflowDefinitionForEditor } from "./workflowEditorValidation";

const buildWorkflow = (steps: WorkflowDefinition["events"][number]["steps"]): WorkflowDefinition => ({
  schema_version: 4,
  id: buildWorkflowId("00000000-0000-4000-8000-000000000001"),
  name: "Validation Test Workflow",
  enabled: true,
  events: [
    {
      id: "before-stream-start",
      trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
      steps,
    },
  ],
  execution_priority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  on_error: "continue",
});

describe("validateWorkflowDefinitionForEditor", () => {
  it("requires guard.max_runs when pause_generation exists", () => {
    const issues = validateWorkflowDefinitionForEditor(
      buildWorkflow([{ type: WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION }]),
    );

    expect(issues).toContainEqual({ code: "guard_max_runs_required", eventIndex: 0 });
  });

  it("requires llm_task model and prompt_template", () => {
    const issues = validateWorkflowDefinitionForEditor(
      buildWorkflow([{ type: WORKFLOW_STEP_TYPE.RUN_LLM_TASK, params: { model: "", prompt_template: "" } }]),
    );

    expect(issues).toContainEqual({ code: "llm_task_model_required", eventIndex: 0, stepIndex: 0 });
    expect(issues).toContainEqual({ code: "llm_task_prompt_required", eventIndex: 0, stepIndex: 0 });
  });

  it("requires positive max_runs", () => {
    const issues = validateWorkflowDefinitionForEditor(
      buildWorkflow([{ type: WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS, params: { max_runs: 0 } }]),
    );

    expect(issues).toContainEqual({ code: "guard_max_runs_positive", eventIndex: 0, stepIndex: 0 });
  });

  it("requires transform.text operations", () => {
    const issues = validateWorkflowDefinitionForEditor(
      buildWorkflow([{ type: WORKFLOW_STEP_TYPE.TRANSFORM_TEXT, params: { input: "x", operations: [] } }]),
    );

    expect(issues).toContainEqual({ code: "transform_text_operations_required", eventIndex: 0, stepIndex: 0 });
  });

  it("accepts guarded pause workflow with valid llm_task", () => {
    const issues = validateWorkflowDefinitionForEditor(
      buildWorkflow([
        { type: WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS, params: { max_runs: 2 } },
        { type: WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION },
        {
          type: WORKFLOW_STEP_TYPE.RUN_LLM_TASK,
          params: { model: "gpt-5-mini", prompt_template: "hello" },
        },
      ]),
    );

    expect(issues).toEqual([]);
  });
});

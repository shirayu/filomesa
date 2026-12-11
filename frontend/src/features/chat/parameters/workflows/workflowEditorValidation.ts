import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import type { WorkflowDefinition, WorkflowStepDefinition } from "../../automation/types";

export type WorkflowEditorValidationIssue =
  | { code: "guard_max_runs_required"; eventIndex: number }
  | { code: "guard_max_runs_positive"; eventIndex: number; stepIndex: number }
  | { code: "llm_task_model_required"; eventIndex: number; stepIndex: number }
  | { code: "llm_task_prompt_required"; eventIndex: number; stepIndex: number }
  | { code: "transform_text_operations_required"; eventIndex: number; stepIndex: number };

type StepValidationIssue =
  | { code: "guard_max_runs_positive"; stepIndex: number }
  | { code: "llm_task_model_required"; stepIndex: number }
  | { code: "llm_task_prompt_required"; stepIndex: number }
  | { code: "transform_text_operations_required"; stepIndex: number };

const isRecord = (value: unknown): value is Record<string, unknown> => {
  return value !== null && typeof value === "object" && !Array.isArray(value);
};

const hasPauseOrResumeStep = (steps: readonly WorkflowStepDefinition[]): boolean => {
  return steps.some(
    (step) =>
      step.type === WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION ||
      step.type === WORKFLOW_STEP_TYPE.CONTROL_RESUME_GENERATION,
  );
};

const hasGuardMaxRunsStep = (steps: readonly WorkflowStepDefinition[]): boolean => {
  return steps.some((step) => step.type === WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS);
};

const validateGuardMaxRunsStep = (params: Record<string, unknown>, stepIndex: number): StepValidationIssue[] => {
  const maxRuns = params.max_runs;
  if (Number.isInteger(maxRuns) && Number(maxRuns) > 0) {
    return [];
  }
  return [{ code: "guard_max_runs_positive", stepIndex }];
};

const validateLlmTaskStep = (params: Record<string, unknown>, stepIndex: number): StepValidationIssue[] => {
  const issues: StepValidationIssue[] = [];
  if (typeof params.model !== "string" || params.model.trim().length === 0) {
    issues.push({ code: "llm_task_model_required", stepIndex });
  }
  if (typeof params.prompt_template !== "string" || params.prompt_template.trim().length === 0) {
    issues.push({ code: "llm_task_prompt_required", stepIndex });
  }
  return issues;
};

const validateTransformTextStep = (params: Record<string, unknown>, stepIndex: number): StepValidationIssue[] => {
  if (Array.isArray(params.operations) && params.operations.length > 0) {
    return [];
  }
  return [{ code: "transform_text_operations_required", stepIndex }];
};

const validateStep = (step: WorkflowStepDefinition, stepIndex: number): StepValidationIssue[] => {
  const params = isRecord(step.params) ? step.params : {};

  if (step.type === WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS) {
    return validateGuardMaxRunsStep(params, stepIndex);
  }
  if (step.type === WORKFLOW_STEP_TYPE.RUN_LLM_TASK) {
    return validateLlmTaskStep(params, stepIndex);
  }
  if (step.type === WORKFLOW_STEP_TYPE.TRANSFORM_TEXT) {
    return validateTransformTextStep(params, stepIndex);
  }
  return [];
};

export const validateWorkflowDefinitionForEditor = (workflow: WorkflowDefinition): WorkflowEditorValidationIssue[] => {
  const issues: WorkflowEditorValidationIssue[] = [];

  workflow.events.forEach((event, eventIndex) => {
    if (hasPauseOrResumeStep(event.steps) && !hasGuardMaxRunsStep(event.steps)) {
      issues.push({ code: "guard_max_runs_required", eventIndex });
    }

    event.steps.forEach((step, stepIndex) => {
      issues.push(...validateStep(step, stepIndex).map((issue) => ({ ...issue, eventIndex })));
    });
  });

  return issues;
};

import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import { createExecutionError } from "./executor.errors";
import type { AutomationGuardStore } from "./guards";
import type { AutomationStreamControlStore } from "./streamControl";
import { resolveAutomationStreamControllerScope } from "./streamControl";
import type { JsonObject, StepInput, StepOutput } from "./types";

export interface StepExecutionContext {
  workflowStepTypes?: readonly string[];
  streamControlStore: AutomationStreamControlStore;
  guardStore: AutomationGuardStore;
  shouldDeferStepFallback?: (error: unknown) => boolean;
  signal?: AbortSignal;
}

const PAUSE_RESUME_GUARD_REQUIRED_ERROR =
  "step.control.pause_generation and step.control.resume_generation require step.guard.max_runs in the same workflow";

const assertPauseResumeGuardRequirement = (context: StepExecutionContext | undefined): void => {
  if (!context?.workflowStepTypes?.includes(WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS)) {
    throw createExecutionError(PAUSE_RESUME_GUARD_REQUIRED_ERROR);
  }
};

export const executeStopWorkflowStep = (): StepOutput<null> => {
  return {
    patch: {},
    result: null,
    control: "stop_workflow",
  };
};

export const executePauseGenerationStep = (
  input: StepInput,
  context: StepExecutionContext | undefined,
): StepOutput<JsonObject> => {
  assertPauseResumeGuardRequirement(context);
  const scope = resolveAutomationStreamControllerScope(input);
  if (!context) throw createExecutionError("automation step execution requires runtime-owned stores");
  const streamController = context.streamControlStore.require(scope);
  streamController.pause();
  return {
    patch: {},
    result: {
      paused: true,
    },
    control: "continue",
  };
};

export const executeResumeGenerationStep = (
  input: StepInput,
  context: StepExecutionContext | undefined,
): StepOutput<JsonObject> => {
  assertPauseResumeGuardRequirement(context);
  const scope = resolveAutomationStreamControllerScope(input);
  if (!context) throw createExecutionError("automation step execution requires runtime-owned stores");
  const streamController = context.streamControlStore.require(scope);
  streamController.resume();
  context.streamControlStore.markResumeBlocked(input.workflow.id, input.workflow.run_id);
  return {
    patch: {},
    result: {
      resumed: true,
    },
    control: "continue",
  };
};

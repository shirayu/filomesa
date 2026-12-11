import { WORKFLOW_DEFAULTS, WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import type { WhenEvaluationContext } from "./evaluator.runtime";
import { evaluateWhenExpressionImpl } from "./evaluator.runtime";
import { resolveWorkflowInputValues } from "./inputValues";
import type { WorkflowDefinition, WorkflowEventDefinition } from "./types";

export interface SelectedWorkflowEvent {
  workflow: WorkflowDefinition;
  event: WorkflowEventDefinition;
}

export interface WorkflowSelectionInput {
  workflows: readonly WorkflowDefinition[];
  trigger: string;
  context: WhenEvaluationContext;
}

const compareWorkflowEventPriority = (left: SelectedWorkflowEvent, right: SelectedWorkflowEvent): number => {
  const leftPriority = left.workflow.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
  const rightPriority = right.workflow.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
  if (leftPriority !== rightPriority) {
    return leftPriority - rightPriority;
  }
  const idCompare = left.workflow.id.localeCompare(right.workflow.id);
  if (idCompare !== 0) {
    return idCompare;
  }
  return left.event.id.localeCompare(right.event.id);
};

export const selectEventsForTriggerImpl = ({
  workflows,
  trigger,
  context,
}: WorkflowSelectionInput): SelectedWorkflowEvent[] => {
  const candidates: SelectedWorkflowEvent[] = [];
  for (const workflow of workflows) {
    if (!workflow.enabled) continue;
    for (const event of workflow.events) {
      if (event.trigger !== trigger) continue;
      if (event.enabled === false) continue;
      if (
        !evaluateWhenExpressionImpl(event.when ?? WORKFLOW_DEFAULTS.WHEN, {
          ...context,
          inputs: resolveWorkflowInputValues(workflow),
        })
      )
        continue;
      candidates.push({ workflow, event });
    }
  }
  return candidates.slice().sort(compareWorkflowEventPriority);
};

export const selectUiActionEventsForWorkflowImpl = (
  workflow: WorkflowDefinition,
  context: WhenEvaluationContext,
): WorkflowEventDefinition[] => {
  return workflow.events.filter(
    (event) =>
      event.trigger === WORKFLOW_TRIGGER_TYPE.CHAT_WORKFLOW_UI_ACTION &&
      event.enabled !== false &&
      evaluateWhenExpressionImpl(event.when ?? WORKFLOW_DEFAULTS.WHEN, {
        ...context,
        inputs: resolveWorkflowInputValues(workflow),
      }),
  );
};

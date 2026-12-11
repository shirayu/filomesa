import type { WorkflowId, WorkflowRunId } from "@/types/semantic-types.gen";
import type { NotifyUserDescriptor } from "./executor.notify";
import type { AutomationGuardStore } from "./guards";
import type { executeWorkflowForTriggerEvent, WorkflowExecutionState } from "./runtime.execution";
import type { DiagnosticStepTrace } from "./runtime.execution.types";
import type { AutomationStreamControlStore } from "./streamControl";
import type { AutomationTriggerEvent, ComposerAction, InteractionDefinition, WorkflowDefinition } from "./types";

export interface StreamDispatchResult {
  interactions: InteractionDefinition[];
  interactionStates?: Array<{ workflow_id: WorkflowId; interactions: InteractionDefinition[] }>;
  composerActions: ComposerAction[];
  debugTrace: DiagnosticStepTrace[];
  selectedWorkflowIds: WorkflowId[];
}

export interface StreamWorkflowFlight {
  currentPromise: Promise<StreamDispatchResult> | null;
  latestEvent: AutomationTriggerEvent | null;
  running: boolean;
}

export type StreamWorkflowEventState = { workflowId: WorkflowId; state: WorkflowExecutionState };

export const EMPTY_DISPATCH_RESULT: StreamDispatchResult = {
  interactions: [],
  interactionStates: [],
  composerActions: [],
  debugTrace: [],
  selectedWorkflowIds: [],
};

export interface StreamAutomationRuntimeOptions {
  // lint: primitive-type-exempt - client-side UI identifier
  chatScopeId: string;
  runId: WorkflowRunId;
  workflows?: readonly WorkflowDefinition[];
  executeWorkflowEvent?: typeof executeWorkflowForTriggerEvent;
  streamControlStore?: AutomationStreamControlStore;
  guardStore?: AutomationGuardStore;
  onNotification?: (notification: NotifyUserDescriptor) => void;
}

export interface StreamAutomationRuntime {
  dispatch: (event: AutomationTriggerEvent) => Promise<StreamDispatchResult>;
  awaitIdle: () => Promise<void>;
  cleanup: () => void;
  stop: () => void;
}

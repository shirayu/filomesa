import type { ProviderRequestPatchMode } from "@/types/api/contracts.gen";
import type { DurationMilliseconds, WorkflowInteractionId } from "@/types/semantic-types.gen";
import {
  type InteractionComponent,
  type InteractionKind,
  type UserMessageSubmittedSourceKind,
  WORKFLOW_STEP_TYPE,
  WORKFLOW_TRIGGER_TYPE,
  type WorkflowStepTraceStatus,
} from "@/types/workflow/contracts.gen";
import type {
  BeforeStreamStartChatPayload,
  BeforeStreamStartEventPayload,
  JsonLogicExpression,
  JsonObject,
  JsonPrimitive,
  JsonValue,
  SessionOpenedEventPayload,
  StepError,
  StepOutput as StepOutputBase,
  StepPatch,
  StreamChatPayload,
  StreamChunkReceivedEventPayload,
  StreamChunkReceivedStreamPayload,
  StreamFinishedEventPayload,
  StreamFinishedStreamPayload,
  UserMessageSubmittedEventPayload,
  WorkflowDefinition as WorkflowContractDefinition,
  WorkflowEventDefinition as WorkflowContractEventDefinition,
  RuntimeBudget as WorkflowContractRuntimeBudget,
  StepDefinition as WorkflowContractStepDefinition,
  StepInput as WorkflowContractStepInput,
  WorkflowRuntimeContext,
  WorkflowControl as WorkflowStepControl,
  WorkflowStepTrace,
  WorkflowUiActionEventPayload,
  WorkflowUiActionPayload,
} from "@/types/workflow/types.gen";

export type {
  BeforeStreamStartChatPayload,
  BeforeStreamStartEventPayload,
  InteractionComponent,
  InteractionKind,
  JsonLogicExpression,
  JsonObject,
  JsonPrimitive,
  JsonValue,
  SessionOpenedEventPayload,
  StepError,
  StepPatch,
  StreamChatPayload,
  StreamChunkReceivedEventPayload,
  StreamChunkReceivedStreamPayload,
  StreamFinishedEventPayload,
  StreamFinishedStreamPayload,
  UserMessageSubmittedEventPayload,
  UserMessageSubmittedSourceKind,
  WorkflowRuntimeContext,
  WorkflowStepTrace,
  WorkflowStepTraceStatus,
  WorkflowUiActionEventPayload,
  WorkflowUiActionPayload,
};

export type RuntimeBudget = Omit<WorkflowContractRuntimeBudget, "timeout_ms"> & {
  timeout_ms: DurationMilliseconds;
};

export type StepInput = Omit<WorkflowContractStepInput, "runtime"> & {
  runtime: RuntimeBudget;
  inputs?: JsonObject;
};

export type StepControl = WorkflowStepControl;
const CORE_TRIGGER_TYPES = [
  WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
  WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED,
  WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED,
] as const;
export const SUPPORTED_TRIGGER_TYPES = [
  ...CORE_TRIGGER_TYPES,
  WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED,
  WORKFLOW_TRIGGER_TYPE.CHAT_SESSION_OPENED,
  WORKFLOW_TRIGGER_TYPE.CHAT_WORKFLOW_UI_ACTION,
] as const;
export type SupportedTriggerType = (typeof SUPPORTED_TRIGGER_TYPES)[number];

export const CORE_STEP_TYPES = [
  WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS,
  WORKFLOW_STEP_TYPE.SET_CHAT_PROMPT_CONFIG,
  WORKFLOW_STEP_TYPE.SET_TITLE_OVERRIDE,
  WORKFLOW_STEP_TYPE.SET_PROVIDER_OPTIONS,
  WORKFLOW_STEP_TYPE.SET_SYSTEM,
  WORKFLOW_STEP_TYPE.SET_VAR,
  WORKFLOW_STEP_TYPE.APPEND_REQUEST_MESSAGE,
  WORKFLOW_STEP_TYPE.SET_REQUEST_CONTEXT,
  WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION,
  WORKFLOW_STEP_TYPE.CONTROL_RESUME_GENERATION,
  WORKFLOW_STEP_TYPE.CONTROL_STOP_WORKFLOW,
  WORKFLOW_STEP_TYPE.RUN_LLM_TASK,
  WORKFLOW_STEP_TYPE.TRANSFORM_TEXT,
  WORKFLOW_STEP_TYPE.TRANSFORM_TEXT_LIST,
  WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS,
] as const;
export const SUPPORTED_STEP_TYPES = [
  ...CORE_STEP_TYPES,
  WORKFLOW_STEP_TYPE.UI_SHOW_INTERACTION,
  WORKFLOW_STEP_TYPE.UI_SET_COMPOSE_INPUT,
  WORKFLOW_STEP_TYPE.EXTRACT_JSON_PATH,
  WORKFLOW_STEP_TYPE.GUARD_COOLDOWN,
  WORKFLOW_STEP_TYPE.NOTIFY_USER,
] as const;
export type SupportedStepType = (typeof SUPPORTED_STEP_TYPES)[number];

export interface WorkflowStepDefinition extends WorkflowContractStepDefinition {
  id?: string;
  params?: JsonObject;
}

export interface WorkflowEventDefinition extends WorkflowContractEventDefinition {
  id: string;
  trigger: string;
  steps: WorkflowStepDefinition[];
  when?: JsonLogicExpression;
  on_error?: StepControl | null;
}

export interface WorkflowDefinition extends WorkflowContractDefinition {
  schema_version: number;
  events: WorkflowEventDefinition[];
  on_error?: StepControl;
  /** Persisted enabled state retained for composer discovery after a chat-local off override. */
  persistedEnabled?: boolean;
}

export interface StepOutputInternal {
  request_messages_mode?: ProviderRequestPatchMode;
  fallback_error?: unknown;
}

export type StepOutput<TResult extends StepOutputBase["result"] = StepOutputBase["result"]> = Omit<
  StepOutputBase,
  "result"
> & {
  result: TResult;
  internal?: StepOutputInternal;
};

export interface InteractionDefinition {
  interaction_id: WorkflowInteractionId;
  interaction_kind: InteractionKind;
  component: InteractionComponent;
  label: string;
  title?: string;
  description?: string;
  variant?: string;
  disabled?: boolean;
  clear_on_action?: boolean;
  payload?: WorkflowUiActionPayload | null;
  display?: JsonObject | null;
  options?: { label: string; value: string }[];
  placeholder?: string;
}

export type StepOutputWithInteraction<TResult extends JsonValue = JsonValue> = StepOutput<TResult> & {
  interaction?: InteractionDefinition;
};

export interface ComposerAction {
  text: string;
}

export type StepOutputWithComposerAction<TResult extends JsonValue = JsonValue> = StepOutput<TResult> & {
  composerAction?: ComposerAction;
};

export interface TriggerEvent<TTrigger extends string, TEvent> {
  trigger: TTrigger;
  event: TEvent;
}

export type BeforeStreamStartTriggerEvent = TriggerEvent<
  typeof WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
  BeforeStreamStartEventPayload
>;
export type StreamChunkReceivedTriggerEvent = TriggerEvent<
  typeof WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED,
  StreamChunkReceivedEventPayload
>;
export type StreamFinishedTriggerEvent = TriggerEvent<
  typeof WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED,
  StreamFinishedEventPayload
>;
export type SessionOpenedTriggerEvent = TriggerEvent<
  typeof WORKFLOW_TRIGGER_TYPE.CHAT_SESSION_OPENED,
  SessionOpenedEventPayload
>;
export type UserMessageSubmittedTriggerEvent = TriggerEvent<
  typeof WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED,
  UserMessageSubmittedEventPayload
>;
export type WorkflowUiActionTriggerEvent = TriggerEvent<
  typeof WORKFLOW_TRIGGER_TYPE.CHAT_WORKFLOW_UI_ACTION,
  WorkflowUiActionEventPayload
>;
export type AutomationTriggerEvent =
  | BeforeStreamStartTriggerEvent
  | UserMessageSubmittedTriggerEvent
  | StreamChunkReceivedTriggerEvent
  | StreamFinishedTriggerEvent
  | SessionOpenedTriggerEvent
  | WorkflowUiActionTriggerEvent;

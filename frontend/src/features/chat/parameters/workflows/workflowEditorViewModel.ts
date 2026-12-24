/**
 * ViewModel for the WorkflowEditorDialog.
 * Separates UI editing state from the persisted WorkflowDefinition.
 */
import type { RuleGroupType } from "react-querybuilder";
import { v4 as uuidv4 } from "uuid";
import { parseWorkflowId, type WorkflowId } from "@/types/semantic-types.gen";
import {
  WORKFLOW_DEFAULTS,
  WORKFLOW_STEP_TYPE,
  WORKFLOW_STEP_TYPES,
  WORKFLOW_TRIGGER_TYPE,
} from "@/types/workflow/contracts.gen";
import type {
  JsonObject,
  JsonValue,
  WorkflowDefinition,
  WorkflowEventDefinition,
  WorkflowStepDefinition,
} from "../../automation/types";
import { CORE_STEP_TYPES, SUPPORTED_STEP_TYPES } from "../../automation/types";
import { jsonLogicToRuleGroup, ruleGroupToJsonLogic } from "./whenConverter";

export const CORE_STEP_TYPE_SET = new Set<string>(CORE_STEP_TYPES);
export const SUPPORTED_STEP_TYPE_SET = new Set<string>(SUPPORTED_STEP_TYPES);

export const ALL_STEP_TYPES = WORKFLOW_STEP_TYPES;

export interface StepViewModel {
  /** Stable UI-only key for list rendering */
  _uiKey: string;
  type: string;
  id?: string;
  /** params as a JSON string for editing, or empty object serialized */
  paramsJson: string;
}

export interface EventViewModel {
  /** Stable UI-only key for list rendering */
  _uiKey: string;
  id: string;
  trigger: string;
  enabled: boolean;
  whenQuery: RuleGroupType;
  steps: StepViewModel[];
  onError: string;
}

export interface WorkflowEditorViewModel {
  /** UI-only key: preserved by form edits, renewed when the whole view model is replaced */
  _uiKey: string;
  id: WorkflowId;
  name: string;
  description: string;
  enabled: boolean;
  events: EventViewModel[];
  inputs?: WorkflowDefinition["inputs"];
  composer_visibility?: WorkflowDefinition["composer_visibility"];
  inputDeclarationsValid: boolean;
  executionPriority: number;
  onError: string;
}

let _counter = 0;
const genKey = (): string => `_step_${++_counter}`;
const createWorkflowId = (): WorkflowId => parseWorkflowId(uuidv4());

const stepToViewModel = (step: WorkflowStepDefinition): StepViewModel => ({
  _uiKey: genKey(),
  type: step.type,
  id: step.id,
  paramsJson: step.params ? JSON.stringify(step.params, null, 2) : "",
});

const eventToViewModel = (event: WorkflowEventDefinition): EventViewModel => ({
  _uiKey: genKey(),
  id: event.id,
  trigger: event.trigger,
  enabled: event.enabled ?? WORKFLOW_DEFAULTS.EVENT_ENABLED,
  whenQuery: jsonLogicToRuleGroup(event.when ?? WORKFLOW_DEFAULTS.WHEN),
  steps: event.steps.map(stepToViewModel),
  onError: event.on_error ?? "",
});

export const definitionToViewModel = (def: WorkflowDefinition): WorkflowEditorViewModel => ({
  _uiKey: genKey(),
  id: def.id,
  name: def.name,
  description: def.description ?? "",
  enabled: def.enabled,
  events: def.events.map(eventToViewModel),
  ...(def.inputs ? { inputs: def.inputs } : {}),
  ...(def.composer_visibility ? { composer_visibility: def.composer_visibility } : {}),
  inputDeclarationsValid: true,
  executionPriority: def.execution_priority ?? WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  onError: def.on_error ?? WORKFLOW_DEFAULTS.ON_ERROR,
});

const parseParamsJson = (paramsJson: string): JsonObject | undefined => {
  const trimmed = paramsJson.trim();
  if (!trimmed) return undefined;

  let parsed: unknown;
  try {
    parsed = JSON.parse(trimmed);
  } catch {
    throw new Error("workflow step params must be valid JSON");
  }

  if (isJsonObject(parsed)) {
    return parsed;
  }

  throw new Error("workflow step params must be a JSON object");
};

const isJsonValue = (value: unknown): value is JsonValue => {
  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean")
    return true;
  if (Array.isArray(value)) return value.every(isJsonValue);
  return value !== null && typeof value === "object" && Object.values(value).every(isJsonValue);
};

const isJsonObject = (value: unknown): value is JsonObject =>
  value !== null && typeof value === "object" && !Array.isArray(value) && isJsonValue(value);

export const viewModelToDefinitionInput = (vm: WorkflowEditorViewModel): Record<string, unknown> => ({
  schema_version: WORKFLOW_DEFAULTS.SCHEMA_VERSION,
  id: vm.id,
  name: vm.name,
  ...(vm.description.trim() ? { description: vm.description.trim() } : {}),
  enabled: vm.enabled,
  execution_priority: vm.executionPriority,
  on_error: vm.onError,
  ...(vm.inputs ? { inputs: vm.inputs } : {}),
  ...(vm.composer_visibility ? { composer_visibility: vm.composer_visibility } : {}),
  events: vm.events.map((event) => ({
    id: event.id,
    trigger: event.trigger,
    enabled: event.enabled,
    ...(event.onError ? { on_error: event.onError } : {}),
    when: ruleGroupToJsonLogic(event.whenQuery),
    steps: event.steps.map((step) => ({
      type: step.type,
      ...(step.id ? { id: step.id } : {}),
      ...(step.paramsJson.trim() ? { params: parseParamsJson(step.paramsJson) } : {}),
    })),
  })),
});

const createDefaultEventViewModel = (id = "main"): EventViewModel => ({
  _uiKey: genKey(),
  id,
  trigger: WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START,
  enabled: WORKFLOW_DEFAULTS.EVENT_ENABLED,
  whenQuery: { combinator: "and", rules: [] },
  steps: [
    {
      _uiKey: genKey(),
      type: WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS,
      paramsJson: "",
    },
  ],
  onError: "",
});

export const createEmptyViewModel = (): WorkflowEditorViewModel => ({
  _uiKey: genKey(),
  id: createWorkflowId(),
  name: "",
  description: "",
  enabled: true,
  events: [createDefaultEventViewModel()],
  executionPriority: WORKFLOW_DEFAULTS.EXECUTION_PRIORITY,
  onError: WORKFLOW_DEFAULTS.ON_ERROR,
  inputDeclarationsValid: true,
});

export const addEvent = (vm: WorkflowEditorViewModel): WorkflowEditorViewModel => ({
  ...vm,
  events: [...vm.events, createDefaultEventViewModel(`event-${vm.events.length + 1}`)],
});

export const removeEvent = (vm: WorkflowEditorViewModel, eventUiKey: string): WorkflowEditorViewModel => ({
  ...vm,
  events: vm.events.length > 1 ? vm.events.filter((event) => event._uiKey !== eventUiKey) : vm.events,
});

export const updateEvent = (
  vm: WorkflowEditorViewModel,
  eventUiKey: string,
  patch: Partial<Omit<EventViewModel, "_uiKey" | "steps">>,
): WorkflowEditorViewModel => ({
  ...vm,
  events: vm.events.map((event) => (event._uiKey === eventUiKey ? { ...event, ...patch } : event)),
});

const updateEventSteps = (
  vm: WorkflowEditorViewModel,
  eventUiKey: string,
  updater: (steps: StepViewModel[]) => StepViewModel[],
): WorkflowEditorViewModel => ({
  ...vm,
  events: vm.events.map((event) => (event._uiKey === eventUiKey ? { ...event, steps: updater(event.steps) } : event)),
});

export const addStep = (vm: WorkflowEditorViewModel, eventUiKey: string, type: string): WorkflowEditorViewModel =>
  updateEventSteps(vm, eventUiKey, (steps) => [...steps, { _uiKey: genKey(), type, paramsJson: "" }]);

export const removeStep = (vm: WorkflowEditorViewModel, eventUiKey: string, uiKey: string): WorkflowEditorViewModel =>
  updateEventSteps(vm, eventUiKey, (steps) => steps.filter((s) => s._uiKey !== uiKey));

export const moveStepUp = (vm: WorkflowEditorViewModel, eventUiKey: string, uiKey: string): WorkflowEditorViewModel => {
  const event = vm.events.find((candidate) => candidate._uiKey === eventUiKey);
  if (!event) return vm;
  const idx = event.steps.findIndex((s) => s._uiKey === uiKey);
  if (idx <= 0) return vm;
  const steps = [...event.steps];
  [steps[idx - 1], steps[idx]] = [steps[idx], steps[idx - 1]];
  return updateEventSteps(vm, eventUiKey, () => steps);
};

export const moveStepDown = (
  vm: WorkflowEditorViewModel,
  eventUiKey: string,
  uiKey: string,
): WorkflowEditorViewModel => {
  const event = vm.events.find((candidate) => candidate._uiKey === eventUiKey);
  if (!event) return vm;
  const idx = event.steps.findIndex((s) => s._uiKey === uiKey);
  if (idx < 0 || idx >= event.steps.length - 1) return vm;
  const steps = [...event.steps];
  [steps[idx], steps[idx + 1]] = [steps[idx + 1], steps[idx]];
  return updateEventSteps(vm, eventUiKey, () => steps);
};

export const updateStep = (
  vm: WorkflowEditorViewModel,
  eventUiKey: string,
  uiKey: string,
  patch: Partial<Omit<StepViewModel, "_uiKey">>,
): WorkflowEditorViewModel =>
  updateEventSteps(vm, eventUiKey, (steps) => steps.map((s) => (s._uiKey === uiKey ? { ...s, ...patch } : s)));

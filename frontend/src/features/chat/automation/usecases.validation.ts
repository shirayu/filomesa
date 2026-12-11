import { validate as isUuid, version as uuidVersion } from "uuid";
import {
  InvalidSemanticIdentifierError,
  parseUserId as parseSemanticUserId,
  parseWorkflowId as parseSemanticWorkflowId,
  type UserId,
  type WorkflowId,
} from "@/types/semantic-types.gen";
import {
  WORKFLOW_DEFAULTS,
  WORKFLOW_PATTERNS,
  WORKFLOW_TRIGGER_TYPES,
  WORKFLOW_USECASE_ERROR_CODE,
} from "@/types/workflow/contracts.gen";

import { validateWhenExpressionImpl } from "./evaluator.validation";
import { assertDeclaredInputReferences, parseWorkflowInputs } from "./inputValidation";
import { getSupportedSchemaVersion, parseSupportedSchemaVersion } from "./schema";
import type { JsonLogicExpression, StepControl, WorkflowDefinition, WorkflowEventDefinition } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";
import { parseSteps, validatePauseResumeRequirements } from "./usecases.validation.step";
import { parseComposerVisibility } from "./workflowComposerVisibility.validation";

const DEFAULT_EXECUTION_PRIORITY = WORKFLOW_DEFAULTS.EXECUTION_PRIORITY;
const DEFAULT_ON_ERROR: StepControl = WORKFLOW_DEFAULTS.ON_ERROR;
const DEFAULT_WHEN: JsonLogicExpression = WORKFLOW_DEFAULTS.WHEN;

const TRIGGER_PATTERN = new RegExp(WORKFLOW_PATTERNS.TRIGGER);
const SUPPORTED_TRIGGER_TYPE_SET = new Set<string>(WORKFLOW_TRIGGER_TYPES);

const ON_ERROR_VALUES = new Set<StepControl>(["continue", "stop_workflow", "fail"]);

const isStepControl = (value: unknown): value is StepControl =>
  typeof value === "string" && [...ON_ERROR_VALUES].some((candidate) => candidate === value);

export const isRecord = (value: unknown): value is Record<string, unknown> => {
  return value !== null && typeof value === "object" && !Array.isArray(value);
};

const isNonEmptyString = (value: unknown): value is string => {
  return typeof value === "string" && value.trim().length > 0;
};

export const assertUserId = (userId: unknown): UserId => {
  if (!isNonEmptyString(userId)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID_USER_ID, "user_id must be a non-empty string");
  }
  try {
    return parseSemanticUserId(userId);
  } catch (error) {
    if (error instanceof InvalidSemanticIdentifierError) {
      throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID_USER_ID, "user_id must be a valid UUID");
    }
    throw error;
  }
};

export const assertWorkflowId = (workflowId: unknown): WorkflowId => {
  if (!isNonEmptyString(workflowId)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "workflowId must be a non-empty string");
  }
  return parseSemanticWorkflowId(workflowId);
};

const parseSchemaVersion = (value: unknown): number => {
  const schemaVersion = parseSupportedSchemaVersion(value);
  if (schemaVersion === null) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `schema_version must be ${getSupportedSchemaVersion()}`,
    );
  }
  return schemaVersion;
};

const parseWorkflowDefinitionId = (value: unknown): WorkflowId => {
  if (!isNonEmptyString(value) || !isUuid(value) || uuidVersion(value) !== 4) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "id must be a UUID v4");
  }
  return parseSemanticWorkflowId(value);
};

const parseWorkflowName = (value: unknown): string => {
  if (!isNonEmptyString(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "name must be a non-empty string");
  }
  return value;
};

const parseWorkflowDescription = (value: unknown): string | undefined => {
  if (value === undefined || value === null) {
    return undefined;
  }
  if (typeof value !== "string") {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "description must be a string");
  }
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : undefined;
};

const parseWorkflowEnabled = (value: unknown): boolean => {
  if (typeof value !== "boolean") {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "enabled must be a boolean");
  }
  return value;
};

const parseTrigger = (value: unknown): string => {
  if (!isNonEmptyString(value) || !TRIGGER_PATTERN.test(value)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      "trigger must follow trigger.<domain_event> format",
    );
  }
  if (!SUPPORTED_TRIGGER_TYPE_SET.has(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "trigger is unsupported");
  }
  return value;
};

const parseExecutionPriority = (value: unknown): number => {
  const executionPriority = value === undefined ? DEFAULT_EXECUTION_PRIORITY : Number(value);
  if (!Number.isInteger(executionPriority)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "execution_priority must be an integer");
  }
  return executionPriority;
};

const parseOnError = (value: unknown): StepControl => {
  const onError = value ?? DEFAULT_ON_ERROR;
  if (!isStepControl(onError)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      "on_error must be continue, stop_workflow, or fail",
    );
  }
  return onError;
};

const parseWhen = (value: unknown): JsonLogicExpression => {
  const when = value === undefined ? DEFAULT_WHEN : value;
  const whenValidation = validateWhenExpressionImpl(when);
  if (!whenValidation.ok) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      whenValidation.error.detail ?? "when expression is invalid",
    );
  }
  return whenValidation.expression;
};

const parseOptionalWhen = (value: unknown): JsonLogicExpression | undefined => {
  if (value === undefined) {
    return undefined;
  }
  return parseWhen(value);
};

const parseEventOnError = (value: unknown): StepControl | null | undefined => {
  if (value === undefined || value === null) {
    return value;
  }
  return parseOnError(value);
};

const parseEventId = (value: unknown, index: number): string => {
  if (!isNonEmptyString(value)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `events[${index}].id must be a non-empty string`,
    );
  }
  return value;
};

const parseWorkflowEvents = (value: unknown): WorkflowEventDefinition[] => {
  if (!Array.isArray(value) || value.length < 1) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "events must be a non-empty array");
  }

  const events = value.map((eventValue, index): WorkflowEventDefinition => {
    if (!isRecord(eventValue)) {
      throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `events[${index}] must be an object`);
    }
    const id = parseEventId(eventValue.id, index);
    const trigger = parseTrigger(eventValue.trigger);
    const steps = parseSteps(eventValue.steps);
    validatePauseResumeRequirements(steps);
    const enabled = typeof eventValue.enabled === "boolean" ? eventValue.enabled : true;
    const when = parseOptionalWhen(eventValue.when);
    const onError = parseEventOnError(eventValue.on_error);
    return {
      id,
      trigger,
      steps,
      enabled,
      ...(when !== undefined ? { when } : {}),
      ...(onError !== undefined ? { on_error: onError } : {}),
    };
  });

  // lint: primitive-type-exempt - workflow-definition-local identifier
  const eventIds = new Set<string>();
  // lint: primitive-type-exempt - workflow-definition-local identifier
  const stepIds = new Set<string>();
  for (const event of events) {
    if (eventIds.has(event.id)) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `duplicate event.id is not allowed: ${event.id}`,
      );
    }
    eventIds.add(event.id);
    for (const step of event.steps) {
      if (!step.id) {
        continue;
      }
      if (stepIds.has(step.id)) {
        throw new WorkflowUseCaseError(
          WORKFLOW_USECASE_ERROR_CODE.INVALID,
          `duplicate step.id is not allowed: ${step.id}`,
        );
      }
      stepIds.add(step.id);
    }
  }

  return events;
};

export const normalizeWorkflowDefinition = (value: unknown): WorkflowDefinition => {
  if (!isRecord(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "workflow must be an object");
  }

  const schemaVersion = parseSchemaVersion(value.schema_version);
  const id = parseWorkflowDefinitionId(value.id);
  const name = parseWorkflowName(value.name);
  const description = parseWorkflowDescription(value.description);
  const inputs = parseWorkflowInputs(value.inputs);
  const composerVisibility = parseComposerVisibility(value.composer_visibility);
  const enabled = parseWorkflowEnabled(value.enabled);
  const events = parseWorkflowEvents(value.events);
  assertDeclaredInputReferences(events, inputs);
  const executionPriority = parseExecutionPriority(value.execution_priority);
  const onError = parseOnError(value.on_error);

  return {
    ...value,
    schema_version: schemaVersion,
    id,
    name,
    description,
    inputs,
    composer_visibility: composerVisibility,
    enabled,
    execution_priority: executionPriority,
    events,
    on_error: onError,
  };
};

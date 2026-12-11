import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import { WORKFLOW_PATTERNS, WORKFLOW_STEP_TYPE, WORKFLOW_USECASE_ERROR_CODE } from "@/types/workflow/contracts.gen";
import { isJsonObject } from "./executor.shared";
import { isWorkflowNotificationLevel } from "./notifyLevels";
import type { JsonObject, WorkflowStepDefinition } from "./types";
import { SUPPORTED_STEP_TYPES } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";
import { validateShowInteractionPayload } from "./usecases.validation.interaction";

const STEP_TYPE_PATTERN = new RegExp(WORKFLOW_PATTERNS.STEP_TYPE);

const SUPPORTED_STEP_TYPE_SET = new Set<string>(SUPPORTED_STEP_TYPES);

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const isNonEmptyString = (value: unknown): value is string => typeof value === "string" && value.trim().length > 0;

const parseStepType = (value: unknown, index: number): string => {
  if (!isNonEmptyString(value) || !STEP_TYPE_PATTERN.test(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `steps[${index}].type is invalid`);
  }
  if (!SUPPORTED_STEP_TYPE_SET.has(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `steps[${index}].type is unsupported`);
  }
  return value;
};

const parseOptionalStepId = (value: unknown, index: number): string | undefined => {
  if (value === undefined || value === null) {
    return undefined;
  }
  if (!isNonEmptyString(value)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].id must be a non-empty string`,
    );
  }
  return value;
};

const parseStepParams = (value: unknown, index: number): JsonObject | undefined => {
  if (value === undefined) {
    return undefined;
  }
  if (!isJsonObject(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `steps[${index}].params must be an object`);
  }
  return value;
};

const validateAppendRequestMessageParams = (
  type: string,
  params: Record<string, unknown> | undefined,
  index: number,
): void => {
  if (type !== WORKFLOW_STEP_TYPE.APPEND_REQUEST_MESSAGE || !params || params.role !== MESSAGE_ROLE.SYSTEM) {
    return;
  }
  throw new WorkflowUseCaseError(
    WORKFLOW_USECASE_ERROR_CODE.INVALID,
    `steps[${index}]: step.append.request_message does not allow role='system'. ` +
      "System messages must be at the beginning of the message list; " +
      "use step.set.chat_prompt_config with manual_prompt_template instead.",
  );
};

const validateExtractJsonPathParams = (
  type: string,
  params: Record<string, unknown> | undefined,
  index: number,
): void => {
  if (type !== WORKFLOW_STEP_TYPE.EXTRACT_JSON_PATH || !params) {
    return;
  }
  const path = params.path;
  if (typeof path !== "string" || path.trim().length === 0) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.path must be a non-empty string`,
    );
  }
  const segments = path.split(".").map((s) => s.trim());
  if (segments.some((s) => s.length === 0)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.path must not contain empty segments`,
    );
  }
  if (!Object.hasOwn(params, "input")) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `steps[${index}].params.input is required`);
  }
};

const validateCooldownParams = (type: string, params: Record<string, unknown> | undefined, index: number): void => {
  if (type !== WORKFLOW_STEP_TYPE.GUARD_COOLDOWN || !params) {
    return;
  }
  const cooldownMs = params.cooldown_ms;
  if (!Number.isInteger(cooldownMs) || typeof cooldownMs !== "number" || cooldownMs <= 0) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.cooldown_ms must be a positive integer`,
    );
  }
};

const validateNotifyUserParams = (type: string, params: Record<string, unknown> | undefined, index: number): void => {
  if (type !== WORKFLOW_STEP_TYPE.NOTIFY_USER || !params) {
    return;
  }
  const level = params.level;
  if (!isWorkflowNotificationLevel(level)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.level must be one of: info, warning, error`,
    );
  }
  const messageTemplate = params.message_template;
  if (typeof messageTemplate !== "string" || messageTemplate.trim().length === 0) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.message_template must be a non-empty string`,
    );
  }
};

const normalizeStep = (stepValue: unknown, index: number): WorkflowStepDefinition => {
  if (!isRecord(stepValue)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `steps[${index}] must be an object`);
  }

  const type = parseStepType(stepValue.type, index);
  const id = parseOptionalStepId(stepValue.id, index);
  const params = parseStepParams(stepValue.params, index);
  validateAppendRequestMessageParams(type, params, index);
  validateExtractJsonPathParams(type, params, index);
  validateCooldownParams(type, params, index);
  validateNotifyUserParams(type, params, index);
  validateShowInteractionPayload(type, params, index);

  return {
    type,
    ...(id !== undefined && id !== null ? { id } : {}),
    ...(params !== undefined ? { params } : {}),
  };
};

export const parseSteps = (value: unknown): WorkflowStepDefinition[] => {
  if (!Array.isArray(value) || value.length < 1) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "steps must be a non-empty array");
  }

  const steps = value.map((step, index) => normalizeStep(step, index));
  // lint: primitive-type-exempt - workflow-step-local identifier
  const stepIds = new Set<string>();
  for (const step of steps) {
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
  return steps;
};

export const validatePauseResumeRequirements = (steps: WorkflowStepDefinition[]): void => {
  const hasPauseOrResume = steps.some(
    (step) =>
      step.type === WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION ||
      step.type === WORKFLOW_STEP_TYPE.CONTROL_RESUME_GENERATION,
  );
  if (!hasPauseOrResume) {
    return;
  }

  const hasGuardMaxRuns = steps.some((step) => step.type === WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS);
  if (!hasGuardMaxRuns) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      "step.control.pause_generation and step.control.resume_generation require step.guard.max_runs in the same workflow",
    );
  }
};

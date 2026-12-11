import { WORKFLOW_CONTRACT_KEYS, WORKFLOW_USECASE_ERROR_CODE } from "@/types/workflow/contracts.gen";
import { fromWorkflowMini62Id, toWorkflowMini62Id } from "@/utils/workflowMini62Id";
import type { WorkflowDefinition } from "./types";
import { WorkflowUseCaseError } from "./usecases.error";
import { isRecord, normalizeWorkflowDefinition } from "./usecases.validation";

const WORKFLOW_REQUIRED_KEYS = WORKFLOW_CONTRACT_KEYS.WORKFLOW_REQUIRED;
const WORKFLOW_OPTIONAL_KEYS = WORKFLOW_CONTRACT_KEYS.WORKFLOW_OPTIONAL;
const EVENT_REQUIRED_KEYS = WORKFLOW_CONTRACT_KEYS.EVENT_REQUIRED;
const EVENT_OPTIONAL_KEYS = WORKFLOW_CONTRACT_KEYS.EVENT_OPTIONAL;
const STEP_REQUIRED_KEYS = WORKFLOW_CONTRACT_KEYS.STEP_REQUIRED;
const STEP_OPTIONAL_KEYS = WORKFLOW_CONTRACT_KEYS.STEP_OPTIONAL;

const ALLOWED_WORKFLOW_KEYS = new Set<string>([...WORKFLOW_REQUIRED_KEYS, ...WORKFLOW_OPTIONAL_KEYS]);
const ALLOWED_EVENT_KEYS = new Set<string>([...EVENT_REQUIRED_KEYS, ...EVENT_OPTIONAL_KEYS]);
const ALLOWED_STEP_KEYS = new Set<string>([...STEP_REQUIRED_KEYS, ...STEP_OPTIONAL_KEYS]);

const assertNoUnknownKeys = (
  value: Record<string, unknown>,
  allowedKeys: ReadonlySet<string>,
  context: string,
): void => {
  for (const key of Object.keys(value)) {
    if (!allowedKeys.has(key)) {
      throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `${context} has unknown key: ${key}`);
    }
  }
};

const assertHasRequiredKeys = (
  value: Record<string, unknown>,
  requiredKeys: readonly string[],
  context: string,
): void => {
  for (const key of requiredKeys) {
    if (!(key in value)) {
      throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `${context} is missing required key: ${key}`);
    }
  }
};

const assertImportShape = (value: unknown): void => {
  if (!isRecord(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "workflow JSON must be an object");
  }

  assertNoUnknownKeys(value, ALLOWED_WORKFLOW_KEYS, "workflow");
  assertHasRequiredKeys(value, WORKFLOW_REQUIRED_KEYS, "workflow");

  if (!Array.isArray(value.events)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "workflow.events must be an array");
  }

  for (const [eventIndex, event] of value.events.entries()) {
    if (!isRecord(event)) {
      throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, `events[${eventIndex}] must be an object`);
    }
    assertNoUnknownKeys(event, ALLOWED_EVENT_KEYS, `events[${eventIndex}]`);
    assertHasRequiredKeys(event, EVENT_REQUIRED_KEYS, `events[${eventIndex}]`);

    if (!Array.isArray(event.steps)) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `events[${eventIndex}].steps must be an array`,
      );
    }
    for (const [stepIndex, step] of event.steps.entries()) {
      if (!isRecord(step)) {
        throw new WorkflowUseCaseError(
          WORKFLOW_USECASE_ERROR_CODE.INVALID,
          `events[${eventIndex}].steps[${stepIndex}] must be an object`,
        );
      }
      assertNoUnknownKeys(step, ALLOWED_STEP_KEYS, `events[${eventIndex}].steps[${stepIndex}]`);
      assertHasRequiredKeys(step, STEP_REQUIRED_KEYS, `events[${eventIndex}].steps[${stepIndex}]`);
    }
  }
};

const toExportWorkflow = (definition: WorkflowDefinition): Record<string, unknown> => {
  const normalized = normalizeWorkflowDefinition(definition);
  return { ...normalized, id: toWorkflowMini62Id(normalized.id) };
};

const toImportWorkflow = (value: unknown): WorkflowDefinition => {
  assertImportShape(value);

  if (!isRecord(value)) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "workflow JSON must be an object");
  }

  const normalizedInput = {
    ...value,
    id: typeof value.id === "string" ? fromWorkflowMini62Id(value.id) : value.id,
  };
  return normalizeWorkflowDefinition(normalizedInput);
};

const parseJson = (json: string): unknown => {
  try {
    return JSON.parse(json);
  } catch {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "workflow JSON must be valid JSON");
  }
};

const parseJsonl = (jsonl: string): unknown[] => {
  const lines = jsonl
    .split(/\r?\n/u)
    .map((line) => line.trim())
    .filter((line) => line.length > 0);

  if (lines.length === 0) {
    throw new WorkflowUseCaseError(WORKFLOW_USECASE_ERROR_CODE.INVALID, "workflow JSON must be valid JSON");
  }

  return lines.map((line, index) => {
    try {
      return JSON.parse(line);
    } catch {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `workflow JSONL line ${index + 1} must be valid JSON`,
      );
    }
  });
};

const parseWorkflowImportPayload = (json: string): unknown | unknown[] => {
  try {
    return parseJson(json);
  } catch (error) {
    if (!(error instanceof WorkflowUseCaseError)) {
      throw error;
    }
    return parseJsonl(json);
  }
};

export const importWorkflow = (json: string): WorkflowDefinition => {
  const parsed = parseWorkflowImportPayload(json);

  if (Array.isArray(parsed)) {
    if (parsed.length !== 1) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        "workflow import payload must contain exactly one workflow",
      );
    }
    return importWorkflow(JSON.stringify(parsed[0]));
  }

  try {
    return toImportWorkflow(parsed);
  } catch (error) {
    if (error instanceof WorkflowUseCaseError) {
      throw error;
    }
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `workflow is invalid: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
};

export const exportWorkflow = (definition: WorkflowDefinition): string => {
  return JSON.stringify(toExportWorkflow(definition), null, 2);
};

export const importWorkflows = (json: string): WorkflowDefinition[] => {
  const parsed = parseWorkflowImportPayload(json);

  if (!Array.isArray(parsed)) {
    return [importWorkflow(json)];
  }

  const normalized = parsed.map((item, index) => {
    try {
      return toImportWorkflow(item);
    } catch (error) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `workflows[${index}] is invalid: ${error instanceof Error ? error.message : String(error)}`,
      );
    }
  });

  const seen = new Set<string>();
  for (const workflow of normalized) {
    if (seen.has(workflow.id)) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.DUPLICATE_ID,
        `workflow id is duplicated in import payload: ${workflow.id}`,
      );
    }
    seen.add(workflow.id);
  }

  return normalized;
};

export const exportWorkflows = (definitions: readonly WorkflowDefinition[]): string => {
  return JSON.stringify(
    definitions.map((definition) => toExportWorkflow(definition)),
    null,
    2,
  );
};

import {
  INTERACTION_COMPONENT,
  INTERACTION_KIND,
  INTERACTION_KINDS,
  INTERACTION_VARIANTS,
  WORKFLOW_STEP_TYPE,
  WORKFLOW_USECASE_ERROR_CODE,
} from "@/types/workflow/contracts.gen";
import { WorkflowUseCaseError } from "./usecases.error";

const INTERACTION_KIND_SET = new Set<string>(INTERACTION_KINDS);
const INTERACTION_VARIANT_SET = new Set<string>(INTERACTION_VARIANTS);
const VALID_INTERACTION_PAIRS = new Set<string>([
  `${INTERACTION_KIND.ACTION}/${INTERACTION_COMPONENT.BUTTON}`,
  `${INTERACTION_KIND.DISPLAY}/${INTERACTION_COMPONENT.NOTICE}`,
  `${INTERACTION_KIND.CONFIRMATION}/${INTERACTION_COMPONENT.BUTTON}`,
  `${INTERACTION_KIND.SELECTION}/${INTERACTION_COMPONENT.BUTTON_GROUP}`,
  `${INTERACTION_KIND.INPUT}/${INTERACTION_COMPONENT.TEXT_INPUT}`,
]);
const PAYLOAD_REJECTED_KINDS = new Set<string>([INTERACTION_KIND.SELECTION, INTERACTION_KIND.INPUT]);

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const isNonEmptyString = (value: unknown): value is string => typeof value === "string" && value.trim().length > 0;

const validateInteractionPairAndVariant = (params: Record<string, unknown>, index: number): void => {
  const kind = params.interaction_kind;
  const component = params.component;
  if (
    typeof kind === "string" &&
    typeof component === "string" &&
    INTERACTION_KIND_SET.has(kind) &&
    !VALID_INTERACTION_PAIRS.has(`${kind}/${component}`)
  ) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params has unsupported interaction_kind/component pair: ${kind}/${component}`,
    );
  }
  const variant = params.variant;
  if (variant !== undefined && (typeof variant !== "string" || !INTERACTION_VARIANT_SET.has(variant))) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.variant has unsupported value: ${variant}`,
    );
  }
};

const validateInteractionActionPayload = (params: Record<string, unknown>, index: number): void => {
  const payload = params.payload;
  if (payload === undefined || payload === null) {
    return;
  }
  if (!isRecord(payload)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.payload must be an object`,
    );
  }
  for (const key of Object.keys(payload)) {
    if (key !== "action") {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `steps[${index}].params.payload has unknown key: ${key}`,
      );
    }
  }
  if (!isNonEmptyString(payload.action)) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.payload.action must be a non-empty string`,
    );
  }
};

const validateSelectionOptions = (params: Record<string, unknown>, index: number): void => {
  const options = params.options;
  const optionsFrom = params.options_from;
  const hasOptions = options !== undefined;
  const hasOptionsFrom = optionsFrom !== undefined && optionsFrom !== null;
  if (hasOptions && hasOptionsFrom) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params must include only one of options or options_from for 'selection'`,
    );
  }
  if (!hasOptions && !hasOptionsFrom) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params must include options or options_from for 'selection'`,
    );
  }
  if (hasOptionsFrom) {
    if (!isRecord(optionsFrom) || !isNonEmptyString(optionsFrom.var)) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `steps[${index}].params.options_from must be { var: string }`,
      );
    }
    return;
  }
  if (!Array.isArray(options) || options.length === 0) {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.options must be a non-empty array for 'selection'`,
    );
  }
  for (const item of options) {
    if (!isRecord(item) || typeof item.label !== "string" || typeof item.value !== "string") {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `steps[${index}].params.options items must have string 'label' and 'value'`,
      );
    }
  }
};

export const validateShowInteractionPayload = (
  type: string,
  params: Record<string, unknown> | undefined,
  index: number,
): void => {
  if (type !== WORKFLOW_STEP_TYPE.UI_SHOW_INTERACTION || !params) {
    return;
  }
  validateInteractionPairAndVariant(params, index);
  const kind = params.interaction_kind;
  if (typeof kind === "string" && PAYLOAD_REJECTED_KINDS.has(kind)) {
    if (params.payload !== undefined && params.payload !== null) {
      throw new WorkflowUseCaseError(
        WORKFLOW_USECASE_ERROR_CODE.INVALID,
        `steps[${index}].params.payload is not allowed for '${kind}'; use 'options' or 'value' instead`,
      );
    }
  } else {
    validateInteractionActionPayload(params, index);
  }
  if (kind === INTERACTION_KIND.SELECTION) {
    validateSelectionOptions(params, index);
  }
  const clearOnAction = params.clear_on_action;
  if (clearOnAction !== undefined && typeof clearOnAction !== "boolean") {
    throw new WorkflowUseCaseError(
      WORKFLOW_USECASE_ERROR_CODE.INVALID,
      `steps[${index}].params.clear_on_action must be a boolean`,
    );
  }
};

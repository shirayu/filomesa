import { trustedWorkflowInteractionId } from "@/types/semantic-types.gen";
import {
  INTERACTION_COMPONENT,
  INTERACTION_COMPONENTS,
  INTERACTION_KIND,
  INTERACTION_KINDS,
  INTERACTION_VARIANTS,
  type InteractionVariant,
} from "@/types/workflow/contracts.gen";
import { createExecutionError } from "./executor.errors";
import { isJsonObject, resolveJsonPathValue, toJsonValue } from "./executor.shared";
import type {
  ComposerAction,
  InteractionComponent,
  InteractionDefinition,
  InteractionKind,
  JsonObject,
  StepInput,
  StepOutputWithComposerAction,
  StepOutputWithInteraction,
  WorkflowUiActionPayload,
} from "./types";

const isOneOf = <Value extends string>(values: readonly Value[], value: unknown): value is Value =>
  typeof value === "string" && values.some((candidate) => candidate === value);

const isInteractionKind = (value: unknown): value is InteractionKind => isOneOf(INTERACTION_KINDS, value);

const isInteractionComponent = (value: unknown): value is InteractionComponent =>
  isOneOf(INTERACTION_COMPONENTS, value);

const isInteractionVariant = (value: unknown): value is InteractionVariant => isOneOf(INTERACTION_VARIANTS, value);

const interactionToResult = (interaction: InteractionDefinition): JsonObject => {
  const result = toJsonValue(interaction);
  if (!isJsonObject(result)) {
    throw createExecutionError("step.ui.show_interaction produced non-object result");
  }
  return result;
};

type InteractionOption = { label: string; value: string };

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const resolveOptionsFrom = (optionsFrom: unknown, input: StepInput): unknown => {
  if (optionsFrom === undefined || optionsFrom === null) {
    return undefined;
  }
  if (!isRecord(optionsFrom) || typeof optionsFrom.var !== "string") {
    throw createExecutionError("step.ui.show_interaction options_from must be { var: string }", {
      field: "options_from",
    });
  }
  return resolveJsonPathValue(optionsFrom.var, input, {
    invalidPath: (path) => createExecutionError("step.ui.show_interaction options_from.var path is invalid", { path }),
    disallowedNamespace: (path, namespace) =>
      createExecutionError("step.ui.show_interaction options_from.var namespace is not allowed", { path, namespace }),
    unresolvable: (path, failedKey) =>
      createExecutionError("step.ui.show_interaction options_from.var path could not be resolved", {
        path,
        ...(failedKey !== undefined ? { failed_key: failedKey } : {}),
      }),
  });
};

const normalizeInteractionOptionFromResolvedValue = (item: unknown, index: number): InteractionOption => {
  if (typeof item === "string") {
    if (item.length === 0) {
      throw createExecutionError(`step.ui.show_interaction options[${index}] must not be empty`, {
        field: `options[${index}]`,
      });
    }
    return { label: item, value: item };
  }
  if (!isRecord(item) || typeof item.label !== "string" || typeof item.value !== "string") {
    throw createExecutionError(
      `step.ui.show_interaction options[${index}] must be a string or have string 'label' and 'value'`,
      {
        field: `options[${index}]`,
      },
    );
  }
  const { label, value } = item;
  if (label.length === 0 || value.length === 0) {
    throw createExecutionError(`step.ui.show_interaction options[${index}] label and value must not be empty`, {
      field: `options[${index}]`,
    });
  }
  return { label, value };
};

const normalizeStaticInteractionOption = (item: unknown, index: number): InteractionOption => {
  if (!isRecord(item) || typeof item.label !== "string" || typeof item.value !== "string") {
    throw createExecutionError(`step.ui.show_interaction options[${index}] must have string 'label' and 'value'`, {
      field: `options[${index}]`,
    });
  }
  const { label, value } = item;
  return { label, value };
};

const parseInteractionPayload = (
  payload: unknown,
  interactionKind: InteractionKind,
): WorkflowUiActionPayload | null => {
  if (payload === undefined || payload === null) {
    return null;
  }
  if (interactionKind === INTERACTION_KIND.SELECTION || interactionKind === INTERACTION_KIND.INPUT) {
    throw createExecutionError(`step.ui.show_interaction '${interactionKind}' does not support 'payload'`, {
      field: "payload",
    });
  }
  if (!isRecord(payload)) {
    throw createExecutionError("step.ui.show_interaction payload must be an object", {
      field: "payload",
    });
  }
  const payloadObject = payload;
  for (const key of Object.keys(payloadObject)) {
    if (key !== "action") {
      throw createExecutionError(`step.ui.show_interaction payload has unknown key: ${key}`, {
        field: `payload.${key}`,
      });
    }
  }
  const action = payloadObject.action;
  if (typeof action !== "string" || action.trim().length === 0) {
    throw createExecutionError("step.ui.show_interaction payload.action must be a non-empty string", {
      field: "payload.action",
    });
  }
  return { action };
};

const parseInteractionOptions = (
  options: unknown,
  optionsFrom: unknown,
  interactionKind: InteractionKind,
  input: StepInput,
): InteractionOption[] | undefined => {
  if (interactionKind !== INTERACTION_KIND.SELECTION) {
    return undefined;
  }
  const hasOptions = options !== undefined;
  const hasOptionsFrom = optionsFrom !== undefined && optionsFrom !== null;
  if (hasOptions && hasOptionsFrom) {
    throw createExecutionError(
      "step.ui.show_interaction 'selection' requires only one of 'options' or 'options_from'",
      {
        field: "options",
      },
    );
  }
  const resolvedOptions = hasOptions ? options : resolveOptionsFrom(optionsFrom, input);
  if (!Array.isArray(resolvedOptions) || resolvedOptions.length === 0) {
    throw createExecutionError("step.ui.show_interaction 'selection' requires non-empty 'options' or 'options_from'", {
      field: hasOptionsFrom ? "options_from" : "options",
    });
  }
  return resolvedOptions.map((item, index) =>
    hasOptions
      ? normalizeStaticInteractionOption(item, index)
      : normalizeInteractionOptionFromResolvedValue(item, index),
  );
};

export const executeSetComposeInputStep = (params: JsonObject, _input: StepInput): StepOutputWithComposerAction => {
  const textTemplate = params.text_template;
  if (typeof textTemplate !== "string" || textTemplate.trim().length === 0) {
    throw createExecutionError("step.ui.set_compose_input requires non-empty 'text_template'", {
      field: "text_template",
    });
  }
  const composerAction: ComposerAction = { text: textTemplate };
  return {
    patch: {},
    result: { text: textTemplate },
    control: "continue",
    composerAction,
  };
};

export const executeShowInteractionStep = (
  params: JsonObject,
  input: StepInput,
): StepOutputWithInteraction<JsonObject> => {
  const interactionIdParam = params.interaction_id;
  const interactionKind = params.interaction_kind;
  const component = params.component;
  const label = params.label;

  if (typeof interactionIdParam !== "string" || interactionIdParam.trim().length === 0) {
    throw createExecutionError("step.ui.show_interaction requires non-empty 'interaction_id'", {
      field: "interaction_id",
    });
  }
  const interactionId = trustedWorkflowInteractionId(interactionIdParam);
  if (!isInteractionKind(interactionKind)) {
    throw createExecutionError("step.ui.show_interaction requires valid 'interaction_kind'", {
      field: "interaction_kind",
    });
  }
  if (!isInteractionComponent(component)) {
    throw createExecutionError("step.ui.show_interaction requires valid 'component'", {
      field: "component",
    });
  }
  if (typeof label !== "string") {
    throw createExecutionError("step.ui.show_interaction requires string 'label'", {
      field: "label",
    });
  }

  const rawVariant = params.variant;
  if (rawVariant !== undefined && !isInteractionVariant(rawVariant)) {
    throw createExecutionError("step.ui.show_interaction 'variant' has unsupported value", {
      field: "variant",
    });
  }

  const options = parseInteractionOptions(params.options, params.options_from, interactionKind, input);
  const payload = parseInteractionPayload(params.payload, interactionKind);

  const interaction: InteractionDefinition = {
    interaction_id: interactionId,
    interaction_kind: interactionKind,
    component,
    label,
    title: typeof params.title === "string" ? params.title : undefined,
    description: typeof params.description === "string" ? params.description : undefined,
    variant: isInteractionVariant(rawVariant) ? rawVariant : undefined,
    disabled: typeof params.disabled === "boolean" ? params.disabled : false,
    payload,
    display: isJsonObject(params.display) ? params.display : null,
    ...(typeof params.clear_on_action === "boolean" && { clear_on_action: params.clear_on_action }),
    ...(options !== undefined && { options }),
    ...(component === INTERACTION_COMPONENT.TEXT_INPUT &&
      typeof params.placeholder === "string" && { placeholder: params.placeholder }),
  };

  return {
    patch: {},
    result: interactionToResult(interaction),
    control: "continue",
    interaction,
  };
};

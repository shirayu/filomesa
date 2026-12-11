import { WORKFLOW_STEP_TYPE } from "@/types/workflow/contracts.gen";
import {
  executePauseGenerationStep,
  executeResumeGenerationStep,
  executeStopWorkflowStep,
  type StepExecutionContext,
} from "./executor.control";
import { createExecutionError } from "./executor.errors";
import { executeExtractJsonPathStep } from "./executor.extract";
import { executeLlmTaskStep, resetLlmTaskBudgets } from "./executor.llm";
import { executeNotifyUserStep, type NotifyUserDescriptor } from "./executor.notify";
import { executeAppendRequestMessageStep, executeSetRequestContextStep } from "./executor.request";
import { deepMergeJsonObject, isJsonObject, resolveJsonPathValue, toJsonObject, toJsonValue } from "./executor.shared";
import { executeSetTitleOverrideStep } from "./executor.title";
import { executeTransformTextListStep, executeTransformTextStep } from "./executor.transform";
import { executeSetComposeInputStep, executeShowInteractionStep } from "./executor.ui";
import { resolveTemplateValue } from "./templating";
import type {
  ComposerAction,
  JsonObject,
  JsonValue,
  StepInput,
  StepOutput,
  StepOutputWithComposerAction,
  StepOutputWithInteraction,
} from "./types";

export type { ComposerAction };

export { resetLlmTaskBudgets };

export interface AutomationStepDefinition {
  type: string;
  id?: string;
  params?: unknown;
}

type StepExecutionOutput = StepOutputWithInteraction &
  StepOutputWithComposerAction & {
    notification?: NotifyUserDescriptor;
  };

const resolveVarReference = (path: string, input: StepInput): JsonValue => {
  if (path.trim().split(".", 1)[0] === "inputs") {
    throw createExecutionError("step.set.var from.var namespace is not allowed", {
      reference: path,
      namespace: "inputs",
    });
  }
  return resolveJsonPathValue(path, input, {
    invalidPath: (p) => createExecutionError("step.set.var from.var path is invalid", { reference: p }),
    disallowedNamespace: (p, ns) =>
      createExecutionError("step.set.var from.var namespace is not allowed", { reference: p, namespace: ns }),
    unresolvable: (p, failedKey) =>
      createExecutionError("step.set.var from.var path could not be resolved", {
        reference: p,
        ...(failedKey !== undefined ? { failed_key: failedKey } : {}),
      }),
  });
};

const resolveStepParamsWithInput = (params: unknown, input: StepInput): JsonObject => {
  const converted = toJsonValue(params ?? {});
  if (!converted || !isJsonObject(converted)) {
    throw createExecutionError("step params must be an object");
  }
  const resolved = resolveTemplateValue(converted, input);
  if (!isJsonObject(resolved)) {
    throw createExecutionError("step params must resolve to object");
  }
  return resolved;
};

const executeSetChatParamsStep = (params: JsonObject, input: StepInput): StepOutput<JsonObject> => {
  const patch = toJsonObject(params.patch, "patch");
  const baseChat =
    isJsonObject(input.event.chat) && isJsonObject(input.event.chat.chat_params) ? input.event.chat.chat_params : {};
  const merged = deepMergeJsonObject(baseChat, patch);
  return {
    patch: { chat_params: patch },
    result: merged,
    control: "continue",
  };
};

const executeSetChatPromptConfigStep = (params: JsonObject, input: StepInput): StepOutput<JsonObject> => {
  const patch = toJsonObject(params.patch, "patch");
  const baseConfig =
    isJsonObject(input.event.chat) && isJsonObject(input.event.chat.chat_prompt_config)
      ? input.event.chat.chat_prompt_config
      : {};
  const merged = deepMergeJsonObject(baseConfig, patch);
  return {
    patch: { chat_prompt_config: patch },
    result: merged,
    control: "continue",
  };
};

const executeSetProviderOptionsStep = (params: JsonObject): StepOutput<JsonObject> => {
  const options = toJsonObject(params.chat_template_kwargs, "chat_template_kwargs");
  return {
    patch: { provider_request_options: { chat_template_kwargs: options } },
    result: options,
    control: "continue",
  };
};

const executeSetSystemStep = (params: JsonObject, input: StepInput): StepOutput<string> => {
  const contentTemplate = params.content_template;
  if (typeof contentTemplate !== "string") {
    throw createExecutionError("step.set.system requires string 'content_template'", {
      field: "content_template",
    });
  }
  if (contentTemplate.trim().length === 0) {
    throw createExecutionError("step.set.system content_template must not be empty", {
      field: "content_template",
    });
  }

  const baseConfig =
    isJsonObject(input.event.chat) && isJsonObject(input.event.chat.chat_prompt_config)
      ? input.event.chat.chat_prompt_config
      : {};
  const merged = deepMergeJsonObject(baseConfig, { system_prompt: contentTemplate });
  const systemPrompt = merged.system_prompt;
  if (typeof systemPrompt !== "string") {
    throw createExecutionError("step.set.system failed to create string system prompt");
  }

  return {
    patch: { chat_prompt_config: { system_prompt: contentTemplate } },
    result: systemPrompt,
    control: "continue",
  };
};

const executeSetVarStep = (params: JsonObject, input: StepInput): StepOutput<JsonValue> => {
  const name = params.name;
  if (typeof name !== "string" || name.trim().length === 0) {
    throw createExecutionError("step.set.var requires non-empty 'name'", { field: "name" });
  }

  const hasValue = Object.hasOwn(params, "value");
  const hasFrom = Object.hasOwn(params, "from");
  if (hasValue === hasFrom) {
    throw createExecutionError("step.set.var requires exactly one of 'value' or 'from'", {
      has_value: hasValue,
      has_from: hasFrom,
    });
  }

  const resolvedValue = hasValue
    ? params.value
    : isJsonObject(params.from) && typeof params.from.var === "string"
      ? resolveVarReference(params.from.var, input)
      : undefined;

  if (resolvedValue === undefined) {
    if (hasValue) {
      throw createExecutionError("step.set.var 'value' could not be resolved", {
        field: "value",
      });
    }
    throw createExecutionError("step.set.var 'from' must be { var: string }", {
      field: "from",
    });
  }

  return {
    patch: {
      vars: {
        [name]: resolvedValue,
      },
    },
    result: resolvedValue,
    control: "continue",
  };
};

const executeMaxRunsGuardStep = (
  params: JsonObject,
  input: StepInput,
  context: StepExecutionContext | undefined,
): StepOutput<JsonObject> => {
  const maxRuns = params.max_runs;
  if (typeof maxRuns !== "number") {
    throw createExecutionError("step.guard.max_runs requires numeric 'max_runs'", {
      field: "max_runs",
    });
  }

  if (!context) throw createExecutionError("automation step execution requires runtime-owned stores");
  const result = context.guardStore.evaluateMaxRuns(input.workflow.id, input.workflow.run_id, maxRuns);
  return {
    patch: {},
    result: {
      allowed: result.allowed,
      control: result.control,
    },
    control: result.control,
  };
};

const executeCooldownGuardStep = (
  params: JsonObject,
  input: StepInput,
  context: StepExecutionContext | undefined,
): StepOutput<JsonObject> => {
  const cooldownMs = params.cooldown_ms;
  if (typeof cooldownMs !== "number" || !Number.isInteger(cooldownMs) || cooldownMs <= 0) {
    throw createExecutionError("step.guard.cooldown requires positive integer 'cooldown_ms'", {
      field: "cooldown_ms",
    });
  }

  if (!context) throw createExecutionError("automation step execution requires runtime-owned stores");
  const result = context.guardStore.evaluateCooldown(input.workflow.id, cooldownMs);
  return {
    patch: {},
    result: {
      allowed: result.allowed,
      control: result.control,
    },
    control: result.control,
  };
};

const dispatchCoreStep = async (
  type: string,
  params: JsonObject,
  input: StepInput,
  context: StepExecutionContext | undefined,
): Promise<StepOutputWithInteraction | null> => {
  if (type === WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS) return executeSetChatParamsStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.SET_CHAT_PROMPT_CONFIG) return executeSetChatPromptConfigStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.SET_PROVIDER_OPTIONS) return executeSetProviderOptionsStep(params);
  if (type === WORKFLOW_STEP_TYPE.SET_TITLE_OVERRIDE) return executeSetTitleOverrideStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.SET_SYSTEM) return executeSetSystemStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.SET_VAR) return executeSetVarStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.APPEND_REQUEST_MESSAGE) return executeAppendRequestMessageStep(params);
  if (type === WORKFLOW_STEP_TYPE.SET_REQUEST_CONTEXT) return executeSetRequestContextStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.CONTROL_PAUSE_GENERATION) return executePauseGenerationStep(input, context);
  if (type === WORKFLOW_STEP_TYPE.CONTROL_RESUME_GENERATION) return executeResumeGenerationStep(input, context);
  if (type === WORKFLOW_STEP_TYPE.CONTROL_STOP_WORKFLOW) return executeStopWorkflowStep();
  if (type === WORKFLOW_STEP_TYPE.RUN_LLM_TASK) return executeLlmTaskStep(params, input, context);
  if (type === WORKFLOW_STEP_TYPE.TRANSFORM_TEXT) return executeTransformTextStep(params);
  if (type === WORKFLOW_STEP_TYPE.TRANSFORM_TEXT_LIST) return executeTransformTextListStep(params);
  if (type === WORKFLOW_STEP_TYPE.GUARD_MAX_RUNS) return executeMaxRunsGuardStep(params, input, context);
  return null;
};

const dispatchGate8Step = (
  type: string,
  params: JsonObject,
  input: StepInput,
  context: StepExecutionContext | undefined,
): (StepOutputWithInteraction & StepOutputWithComposerAction) | null => {
  if (type === WORKFLOW_STEP_TYPE.UI_SHOW_INTERACTION) return executeShowInteractionStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.UI_SET_COMPOSE_INPUT) return executeSetComposeInputStep(params, input);
  if (type === WORKFLOW_STEP_TYPE.EXTRACT_JSON_PATH) return executeExtractJsonPathStep(params);
  if (type === WORKFLOW_STEP_TYPE.GUARD_COOLDOWN) return executeCooldownGuardStep(params, input, context);
  if (type === WORKFLOW_STEP_TYPE.NOTIFY_USER) return executeNotifyUserStep(params);
  return null;
};

export const executeStep = async (
  step: AutomationStepDefinition,
  input: StepInput,
  context?: StepExecutionContext,
): Promise<StepExecutionOutput> => {
  const resolvedParams = resolveStepParamsWithInput(step.params, input);

  const coreResult = await dispatchCoreStep(step.type, resolvedParams, input, context);
  if (coreResult !== null) return coreResult;

  const gate8Result = dispatchGate8Step(step.type, resolvedParams, input, context);
  if (gate8Result !== null) return gate8Result;

  throw createExecutionError("unsupported step type", { step_type: step.type });
};

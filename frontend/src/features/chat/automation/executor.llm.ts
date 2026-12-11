import { apiClient } from "@/lib/api-client";
import { EXTERNAL_API_ERROR_CODE, MESSAGE_ROLE } from "@/types/api/contracts.gen";
import { chatCompletionsApiChatCompletionsPost } from "@/types/api/sdk.gen";
import {
  type DurationMilliseconds,
  parseDurationMilliseconds,
  parseWireModelId,
  type WorkflowId,
  type WorkflowRunId,
} from "@/types/semantic-types.gen";
import type { StepExecutionContext } from "./executor.control";
import { createExecutionError } from "./executor.errors";
import { createLlmTaskError, normalizeLlmTaskError } from "./executor.llm.errors";
import { extractRequestMessages, type RequestMessageLike } from "./executor.request";
import { isJsonObject } from "./executor.shared";
import type { JsonObject, StepControl, StepInput, StepOutput } from "./types";

interface LlmBudgetState {
  callCount: number;
  tokenCount: number;
}

const LLM_FALLBACK_SET = new Set<Exclude<StepControl, "fail">>(["continue", "stop_workflow"]);
const llmBudgetState = new Map<string, LlmBudgetState>();
const ESTIMATED_CHARACTERS_PER_TOKEN = 4;

const isLlmFallbackControl = (value: unknown): value is Exclude<StepControl, "fail"> =>
  typeof value === "string" && [...LLM_FALLBACK_SET].some((candidate) => candidate === value);

export const resetLlmTaskBudgets = (): void => {
  llmBudgetState.clear();
};

export const clearLlmTaskBudget = (workflowId: WorkflowId, runId: WorkflowRunId): void => {
  llmBudgetState.delete(`${workflowId}:${runId}`);
};

const getLlmBudgetKey = (input: StepInput): string => `${input.workflow.id}:${input.workflow.run_id}`;

const estimateTokenUsage = (messages: RequestMessageLike[], resultText: string): number => {
  const totalCharacters = messages.reduce((sum, message) => sum + message.content.length, 0) + resultText.length;
  return Math.ceil(totalCharacters / ESTIMATED_CHARACTERS_PER_TOKEN);
};

const parseFallbackControl = (value: JsonObject["fallback"]): Exclude<StepControl, "fail"> | null => {
  if (value === undefined) {
    return null;
  }
  if (!isLlmFallbackControl(value)) {
    throw createExecutionError("step.run.llm_task fallback must be continue or stop_workflow", {
      field: "fallback",
    });
  }
  return value;
};

const extractLlmChatState = (input: StepInput) => {
  const chat = isJsonObject(input.event.chat) ? input.event.chat : {};
  return {
    chatParams: isJsonObject(chat.chat_params) ? chat.chat_params : {},
    systemPrompt:
      isJsonObject(chat.chat_prompt_config) && typeof chat.chat_prompt_config.system_prompt === "string"
        ? chat.chat_prompt_config.system_prompt
        : null,
  };
};

const buildLlmTaskMessages = (input: StepInput, promptTemplate: string): RequestMessageLike[] => {
  const messages: RequestMessageLike[] = [...extractRequestMessages(input)];
  const { systemPrompt } = extractLlmChatState(input);

  if (systemPrompt && !messages.some((message) => message.role === MESSAGE_ROLE.SYSTEM)) {
    messages.unshift({ role: MESSAGE_ROLE.SYSTEM, content: systemPrompt });
  }
  messages.push({ role: MESSAGE_ROLE.USER, content: promptTemplate });
  return messages;
};

const assertLlmCallBudgetAvailable = (input: StepInput, currentBudget: LlmBudgetState): void => {
  if (currentBudget.callCount + 1 > input.runtime.llm_call_budget) {
    throw createExecutionError("step.run.llm_task exceeded llm_call_budget", {
      field: "llm_call_budget",
      llm_call_budget: input.runtime.llm_call_budget,
    });
  }
};

const reserveLlmCallBudget = (input: StepInput, budgetKey: string, currentBudget: LlmBudgetState): LlmBudgetState => {
  assertLlmCallBudgetAvailable(input, currentBudget);
  const reservedBudget = {
    callCount: currentBudget.callCount + 1,
    tokenCount: currentBudget.tokenCount,
  };
  llmBudgetState.set(budgetKey, reservedBudget);
  return reservedBudget;
};

const extractLlmResultText = (
  completion: unknown,
  model: string,
): { resultText: string; tokenDelta: number | null } => {
  if (!isJsonObject(completion) || !Array.isArray(completion.choices)) {
    throw createLlmTaskError("step.run.llm_task returned invalid response", EXTERNAL_API_ERROR_CODE.OPENAI_ERROR, {
      model,
    });
  }

  const resultText = completion.choices
    .map((choice) => {
      if (!(choice && typeof choice === "object" && "message" in choice)) {
        return "";
      }
      const message = choice.message;
      if (!(message && typeof message === "object" && "content" in message)) {
        return "";
      }
      return typeof message.content === "string" ? message.content : "";
    })
    .find((content) => content.trim().length > 0);

  if (!resultText) {
    throw createLlmTaskError("step.run.llm_task returned empty content", EXTERNAL_API_ERROR_CODE.OPENAI_ERROR, {
      model,
    });
  }

  const usage = isJsonObject(completion.usage) ? completion.usage : null;
  const tokenDelta = usage && "total_tokens" in usage ? usage.total_tokens : null;
  return {
    resultText,
    tokenDelta: typeof tokenDelta === "number" && Number.isFinite(tokenDelta) ? tokenDelta : null,
  };
};

const assertTokenBudgetAvailable = (input: StepInput, currentBudget: LlmBudgetState, tokenDelta: number): void => {
  if (currentBudget.tokenCount + tokenDelta > input.runtime.max_tokens_budget) {
    throw createExecutionError("step.run.llm_task exceeded max_tokens_budget", {
      field: "max_tokens_budget",
      max_tokens_budget: input.runtime.max_tokens_budget,
    });
  }
};

const callLlmTask = async (
  input: StepInput,
  model: string,
  promptTemplate: string,
  timeoutMs: DurationMilliseconds,
  parentSignal?: AbortSignal,
): Promise<StepOutput<JsonObject>> => {
  const messages = buildLlmTaskMessages(input, promptTemplate);
  const budgetKey = getLlmBudgetKey(input);
  const currentBudget = llmBudgetState.get(budgetKey) ?? { callCount: 0, tokenCount: 0 };
  const { chatParams } = extractLlmChatState(input);
  const reservedBudget = reserveLlmCallBudget(input, budgetKey, currentBudget);

  const controller = new AbortController();
  if (parentSignal?.aborted) throw parentSignal.reason ?? new Error("Automation execution aborted");
  const abortFromParent = () => controller.abort(parentSignal?.reason);
  parentSignal?.addEventListener("abort", abortFromParent, { once: true });
  const timeoutId = globalThis.setTimeout(() => controller.abort(), timeoutMs);
  try {
    const response = await chatCompletionsApiChatCompletionsPost({
      client: apiClient,
      body: {
        model: parseWireModelId(model),
        messages: messages.map((message) => ({ role: message.role, content: message.content })),
        stream: false,
        ...chatParams,
      },
      signal: controller.signal,
    });

    const { resultText, tokenDelta } = extractLlmResultText(response.data, model);
    const effectiveTokenDelta = tokenDelta ?? estimateTokenUsage(messages, resultText);
    assertTokenBudgetAvailable(input, reservedBudget, effectiveTokenDelta);

    llmBudgetState.set(budgetKey, {
      callCount: reservedBudget.callCount,
      tokenCount: reservedBudget.tokenCount + effectiveTokenDelta,
    });

    return {
      patch: {},
      result: { result_text: resultText },
      control: "continue",
    };
  } finally {
    globalThis.clearTimeout(timeoutId);
    parentSignal?.removeEventListener("abort", abortFromParent);
  }
};

export const executeLlmTaskStep = async (
  params: JsonObject,
  input: StepInput,
  context?: StepExecutionContext,
): Promise<StepOutput<JsonObject | null>> => {
  const model = params.model;
  if (typeof model !== "string" || model.trim().length === 0) {
    throw createExecutionError("step.run.llm_task requires non-empty 'model'", { field: "model" });
  }

  const promptTemplate = params.prompt_template;
  if (typeof promptTemplate !== "string" || promptTemplate.trim().length === 0) {
    throw createExecutionError("step.run.llm_task requires non-empty 'prompt_template'", {
      field: "prompt_template",
    });
  }

  const timeoutMsRaw = params.timeout_ms;
  if (
    timeoutMsRaw !== undefined &&
    (!Number.isInteger(timeoutMsRaw) || typeof timeoutMsRaw !== "number" || timeoutMsRaw <= 0)
  ) {
    throw createExecutionError("step.run.llm_task timeout_ms must be a positive integer", {
      field: "timeout_ms",
    });
  }

  const fallback = parseFallbackControl(params.fallback);
  try {
    return await callLlmTask(
      input,
      model,
      promptTemplate,
      timeoutMsRaw === undefined ? input.runtime.timeout_ms : parseDurationMilliseconds(timeoutMsRaw),
      context?.signal,
    );
  } catch (error) {
    if (context?.signal?.aborted) throw error;
    const normalizedError = normalizeLlmTaskError(error, model);
    if (context?.shouldDeferStepFallback?.(normalizedError)) {
      throw normalizedError;
    }
    if (!fallback) {
      throw normalizedError;
    }
    return {
      patch: {},
      result: null,
      control: fallback,
      internal: { fallback_error: normalizedError },
    };
  }
};

import {
  EXTERNAL_API_ERROR_CODE,
  type ExternalApiErrorCode,
  LLM_ERROR_CATEGORY_FALLBACK_CODE,
  type ProviderErrorCode,
} from "@/types/api/contracts.gen";
import { parseProviderErrorCode, parseProviderOrExternalApiErrorCode } from "@/types/errors";
import { createAutomationErrorResponse } from "./executor.errors";

export const createLlmTaskError = (
  detail: string,
  errorCode: ExternalApiErrorCode | ProviderErrorCode,
  context?: Record<string, unknown>,
) => {
  const category = parseProviderErrorCode(errorCode) ? "provider" : "externalApi";
  return createAutomationErrorResponse({
    detail,
    error_code: errorCode,
    category,
    context,
  });
};

const isAutomationExecutionError = (error: unknown): error is Error & { errorResponse: unknown } => {
  return error instanceof Error && "errorResponse" in error;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const extractObjectErrorFields = (
  error: unknown,
): { detail: string; errorCode: string | null; category: unknown; context?: Record<string, unknown> } | null => {
  if (!isRecord(error)) {
    return null;
  }
  const candidate = error;
  const detail =
    typeof candidate.detail === "string"
      ? candidate.detail
      : typeof candidate.message === "string"
        ? candidate.message
        : "step.run.llm_task failed";
  const errorCode = typeof candidate.error_code === "string" ? candidate.error_code : null;
  const category = candidate.category;
  const context = isRecord(candidate.context) ? candidate.context : undefined;
  return { detail, errorCode, category, context };
};

const normalizeProviderOrExternalApiErrorCode = (
  errorCode: string | null,
  category: unknown,
): ProviderErrorCode | ExternalApiErrorCode | null => {
  const parsed = parseProviderOrExternalApiErrorCode(errorCode);
  if (parsed) {
    return parsed;
  }
  if (typeof category === "string") {
    const fallbackCode = Object.entries(LLM_ERROR_CATEGORY_FALLBACK_CODE).find(
      ([fallbackCategory]) => fallbackCategory === category,
    )?.[1];
    return fallbackCode ? parseProviderOrExternalApiErrorCode(fallbackCode) : null;
  }
  return null;
};

const createNormalizedLlmTaskError = (
  errorCode: string | null,
  detail: string,
  model: string,
  category: unknown,
  context?: Record<string, unknown>,
): Error | null => {
  const normalizedCode = normalizeProviderOrExternalApiErrorCode(errorCode, category);
  if (normalizedCode) {
    return createLlmTaskError(detail, normalizedCode, { model, ...context });
  }
  return null;
};

export const normalizeLlmTaskError = (error: unknown, model: string): Error => {
  if (isAutomationExecutionError(error)) {
    return error;
  }

  const extracted = extractObjectErrorFields(error);
  if (extracted) {
    const normalized = createNormalizedLlmTaskError(
      extracted.errorCode,
      extracted.detail,
      model,
      extracted.category,
      extracted.context,
    );
    if (normalized) {
      return normalized;
    }
  }

  if (error instanceof Error && error.name === "AbortError") {
    return createLlmTaskError("step.run.llm_task timed out", EXTERNAL_API_ERROR_CODE.OPENAI_TIMEOUT, { model });
  }

  const detail = error instanceof Error ? error.message : "step.run.llm_task failed";
  return createLlmTaskError(detail, EXTERNAL_API_ERROR_CODE.OPENAI_ERROR, { model });
};

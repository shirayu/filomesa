import { VALIDATION_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ErrorResponse } from "@/types/api/types.gen";
import { createErrorId } from "@/types/errors";
import { ALLOWED_VAR_NAMESPACES, resolveJsonPathValue } from "./executor.shared";
import type { JsonValue, StepInput } from "./types";

const AUTOMATION_TEMPLATE_ERROR_CODE = VALIDATION_ERROR_CODE.FIELD_INVALID;
const TEMPLATE_PATTERN = /{{\s*([^{}]+?)\s*}}/g;
const RESOLVED_STRING_MAX_LENGTH = 10_000;

export class AutomationTemplatingError extends Error {
  public readonly errorResponse: ErrorResponse;

  constructor(errorResponse: ErrorResponse) {
    super(errorResponse.detail ?? "automation templating is not implemented");
    this.name = "AutomationTemplatingError";
    this.errorResponse = errorResponse;
  }
}

const createTemplatingError = (detail: string, context?: Record<string, unknown>): AutomationTemplatingError => {
  return new AutomationTemplatingError({
    detail,
    error_id: createErrorId(),
    error_code: AUTOMATION_TEMPLATE_ERROR_CODE,
    category: "validation",
    workflow_error_policy: null,
    context: {
      module: "chat.automation.templating",
      ...context,
    },
  });
};

const isJsonObject = (value: JsonValue): value is Record<string, JsonValue> =>
  value !== null && typeof value === "object" && !Array.isArray(value);

const isTemplateExpressionOnly = (template: string): RegExpMatchArray | null => {
  const trimmed = template.trim();
  return trimmed.match(/^{{\s*([^{}]+?)\s*}}$/);
};

const resolvePathReference = (path: string, input: StepInput): JsonValue =>
  resolveJsonPathValue(path, input, {
    invalidPath: (p) => createTemplatingError("template reference path is invalid", { reference: p }),
    disallowedNamespace: (p, ns) =>
      createTemplatingError("template namespace is not allowed", {
        reference: p,
        namespace: ns,
        allowed_namespaces: ALLOWED_VAR_NAMESPACES,
      }),
    unresolvable: (p, failedKey) =>
      createTemplatingError("template reference could not be resolved", {
        reference: p,
        ...(failedKey !== undefined ? { failed_key: failedKey } : {}),
      }),
  });

const stringifyReferenceValue = (value: JsonValue): string => {
  if (value === null) {
    return "null";
  }
  if (typeof value === "string") {
    return value;
  }
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return JSON.stringify(value);
};

const resolveTemplateExpression = (expression: string, input: StepInput): JsonValue => {
  const path = expression.trim();
  return resolvePathReference(path, input);
};

const assertStringLengthWithinLimit = (value: string): void => {
  if (value.length > RESOLVED_STRING_MAX_LENGTH) {
    throw createTemplatingError("resolved template string exceeds maximum allowed length", {
      max_length: RESOLVED_STRING_MAX_LENGTH,
      actual_length: value.length,
    });
  }
};

export const resolveTemplateString = (template: string, input: StepInput): string => {
  TEMPLATE_PATTERN.lastIndex = 0;
  const result = template.replace(TEMPLATE_PATTERN, (_, expression: string) => {
    const resolved = resolveTemplateExpression(expression, input);
    return stringifyReferenceValue(resolved);
  });
  assertStringLengthWithinLimit(result);
  return result;
};

export const resolveTemplateValue = (value: JsonValue, input: StepInput): JsonValue => {
  if (typeof value === "string") {
    const wholeExpressionMatch = isTemplateExpressionOnly(value);
    if (wholeExpressionMatch) {
      const resolved = resolveTemplateExpression(wholeExpressionMatch[1], input);
      if (typeof resolved === "string") {
        assertStringLengthWithinLimit(resolved);
      }
      return resolved;
    }
    return resolveTemplateString(value, input);
  }

  if (Array.isArray(value)) {
    return value.map((item) => resolveTemplateValue(item, input));
  }

  if (isJsonObject(value)) {
    return Object.fromEntries(
      Object.entries(value).map(([key, nestedValue]) => [key, resolveTemplateValue(nestedValue, input)]),
    );
  }

  return value;
};

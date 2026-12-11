import type { ErrorResponse, JsonValueOutput } from "@/types/api/types.gen";
import { createErrorId } from "@/types/errors";
import {
  AUTOMATION_VALIDATION_ERROR_CODE,
  resolveWhenValidationLimits,
  WHEN_ALLOWED_OPERATOR_SET,
  type WhenValidationLimits,
} from "./constants";
import type { JsonLogicExpression, JsonObject, JsonValue } from "./types";

interface ValidationContext {
  nodeCount: number;
  limits: WhenValidationLimits;
  allowedOperatorSet: ReadonlySet<string>;
}

export type ValidationResult = { ok: true; expression: JsonLogicExpression } | { ok: false; error: ErrorResponse };

export interface WhenValidationOptions {
  limits?: Partial<WhenValidationLimits>;
  allowedOperators?: readonly string[];
}

const createAutomationValidationError = (
  detail: string,
  context?: { [key: string]: JsonValueOutput },
): ErrorResponse => {
  return {
    detail,
    error_id: createErrorId(),
    error_code: AUTOMATION_VALIDATION_ERROR_CODE,
    category: "validation",
    workflow_error_policy: null,
    context,
  };
};

const isJsonObject = (value: unknown): value is JsonObject => {
  return value !== null && typeof value === "object" && !Array.isArray(value);
};

const isAutomationValidationError = (value: unknown): value is ErrorResponse =>
  isJsonObject(value) &&
  (typeof value.detail === "string" || value.detail === null) &&
  value.error_code === AUTOMATION_VALIDATION_ERROR_CODE &&
  value.category === "validation";

const incrementNodeCount = (ctx: ValidationContext): void => {
  ctx.nodeCount += 1;
  if (ctx.nodeCount > ctx.limits.maxNodeCount) {
    throw createAutomationValidationError("when expression exceeds maximum node count", {
      max_node_count: ctx.limits.maxNodeCount,
    });
  }
};

const validateOperatorObject = (obj: JsonObject, ctx: ValidationContext): [string, JsonValue] => {
  const entries = Object.entries(obj);
  if (entries.length !== 1) {
    throw createAutomationValidationError("when expression object must contain exactly one operator", {
      operator_count: entries.length,
    });
  }

  const [operator, operand] = entries[0];
  if (!ctx.allowedOperatorSet.has(operator)) {
    throw createAutomationValidationError(`operator '${operator}' is not allowed in when expression`, {
      operator,
      allowed_operators: Array.from(ctx.allowedOperatorSet),
    });
  }

  return [operator, operand];
};

const validateExpressionNode = (value: JsonValue, depth: number, ctx: ValidationContext): void => {
  incrementNodeCount(ctx);

  if (depth > ctx.limits.maxDepth) {
    throw createAutomationValidationError("when expression exceeds maximum depth", {
      max_depth: ctx.limits.maxDepth,
      actual_depth: depth,
    });
  }

  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return;
  }

  if (Array.isArray(value)) {
    for (const item of value) {
      validateExpressionNode(item, depth + 1, ctx);
    }
    return;
  }

  const [operator, operand] = validateOperatorObject(value, ctx);
  if ((operator === "and" || operator === "or") && Array.isArray(operand)) {
    if (operand.length > ctx.limits.maxLogicalOperands) {
      throw createAutomationValidationError("logical operator exceeds maximum operand count", {
        operator,
        max_logical_operands: ctx.limits.maxLogicalOperands,
        actual_operands: operand.length,
      });
    }
  }

  validateExpressionNode(operand, depth + 1, ctx);
};

export const validateWhenExpressionImpl = (expression: unknown, options?: WhenValidationOptions): ValidationResult => {
  if (typeof expression === "boolean") {
    return { ok: true, expression };
  }

  if (!isJsonObject(expression)) {
    return {
      ok: false,
      error: createAutomationValidationError("when expression must be a boolean or JsonLogic object"),
    };
  }

  try {
    const limits = resolveWhenValidationLimits(options?.limits);
    const allowedOperatorSet =
      options?.allowedOperators && options.allowedOperators.length > 0
        ? new Set(options.allowedOperators)
        : WHEN_ALLOWED_OPERATOR_SET;

    validateExpressionNode(expression, 1, { nodeCount: 0, limits, allowedOperatorSet });
    return { ok: true, expression };
  } catch (error) {
    if (isAutomationValidationError(error)) {
      return { ok: false, error };
    }

    return {
      ok: false,
      error: createAutomationValidationError("failed to validate when expression"),
    };
  }
};

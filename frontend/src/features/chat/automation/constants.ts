import { VALIDATION_ERROR_CODE } from "@/types/api/contracts.gen";
import { WHEN_ALLOWED_OPERATORS, WHEN_VALIDATION_LIMITS } from "@/types/workflow/contracts.gen";

export const WHEN_ALLOWED_OPERATOR_SET: ReadonlySet<string> = new Set(WHEN_ALLOWED_OPERATORS);

export interface WhenValidationLimits {
  maxDepth: number;
  maxNodeCount: number;
  maxLogicalOperands: number;
}

export const DEFAULT_WHEN_VALIDATION_LIMITS: Readonly<WhenValidationLimits> = {
  maxDepth: WHEN_VALIDATION_LIMITS.MAX_DEPTH,
  maxNodeCount: WHEN_VALIDATION_LIMITS.MAX_NODE_COUNT,
  maxLogicalOperands: WHEN_VALIDATION_LIMITS.MAX_LOGICAL_OPERANDS,
};

const ensurePositiveInteger = (value: unknown, fallback: number): number => {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 1) {
    return fallback;
  }
  return value;
};

export const resolveWhenValidationLimits = (overrides?: Partial<WhenValidationLimits>): WhenValidationLimits => {
  return {
    maxDepth: ensurePositiveInteger(overrides?.maxDepth, DEFAULT_WHEN_VALIDATION_LIMITS.maxDepth),
    maxNodeCount: ensurePositiveInteger(overrides?.maxNodeCount, DEFAULT_WHEN_VALIDATION_LIMITS.maxNodeCount),
    maxLogicalOperands: ensurePositiveInteger(
      overrides?.maxLogicalOperands,
      DEFAULT_WHEN_VALIDATION_LIMITS.maxLogicalOperands,
    ),
  };
};

export const AUTOMATION_VALIDATION_ERROR_CODE = VALIDATION_ERROR_CODE.FIELD_INVALID;

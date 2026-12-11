import jsonLogic from "json-logic-js";
import { validateWhenExpressionImpl } from "./evaluator.validation";
import type { JsonLogicExpression, JsonObject } from "./types";

export interface WhenEvaluationContext {
  event: JsonObject;
  vars?: JsonObject;
  step_result?: JsonObject | null;
  inputs?: JsonObject;
}

export const evaluateWhenExpressionImpl = (
  expression: JsonLogicExpression,
  context: WhenEvaluationContext,
): boolean => {
  if (typeof expression === "boolean") {
    return expression;
  }

  const validationResult = validateWhenExpressionImpl(expression);
  if (!validationResult.ok) {
    return false;
  }

  const scope: JsonObject = {
    event: context.event,
    vars: context.vars ?? {},
    step_result: context.step_result ?? null,
    inputs: context.inputs ?? {},
  };

  try {
    const evaluated = jsonLogic.apply(expression, scope);
    return Boolean(evaluated);
  } catch {
    return false;
  }
};

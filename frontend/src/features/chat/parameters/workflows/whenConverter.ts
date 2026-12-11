/**
 * Converts between JsonLogicExpression (used by the workflow engine)
 * and RuleGroupType (used by react-querybuilder).
 *
 * Only WHEN_ALLOWED_OPERATORS are supported.
 * `true` (default when) is represented as an empty group (no rules).
 */

import type { RuleGroupType } from "react-querybuilder";
import { formatQuery } from "react-querybuilder/formatQuery";
import { parseJsonLogic } from "react-querybuilder/parseJsonLogic";
import { WHEN_ALLOWED_OPERATORS } from "@/types/workflow/contracts.gen";
import type { JsonLogicExpression } from "../../automation/types";

export type { RuleGroupType, RuleType } from "react-querybuilder";

const toRqbOperator = (op: string): { name: string; label: string } | null => {
  if (op === "==") {
    return { name: "=", label: "==" };
  }
  if (op === "!=" || op === "<" || op === "<=" || op === ">" || op === ">=" || op === "in") {
    return { name: op, label: op };
  }
  return null;
};

export const WHEN_RQB_OPERATORS: Array<{ name: string; label: string }> = WHEN_ALLOWED_OPERATORS.map(
  toRqbOperator,
).filter((op): op is { name: string; label: string } => op !== null);

/**
 * Converts a JsonLogicExpression to a RuleGroupType for react-querybuilder.
 * `true` (default / always) → empty group with no rules.
 */
export const jsonLogicToRuleGroup = (when: JsonLogicExpression): RuleGroupType => {
  if (when === true) {
    return { combinator: "and", rules: [] };
  }
  try {
    // parseJsonLogic accepts a JSON string; serialize to bypass strict RQBJsonLogic type
    const parsed = parseJsonLogic(JSON.stringify(when));
    return isRuleGroupType(parsed) ? parsed : { combinator: "and", rules: [] };
  } catch {
    // Fallback: empty group
    return { combinator: "and", rules: [] };
  }
};

/**
 * Converts a RuleGroupType back to a JsonLogicExpression.
 * Empty group (no rules) → `true`.
 */
export const ruleGroupToJsonLogic = (query: RuleGroupType): JsonLogicExpression => {
  if (query.rules.length === 0) {
    return true;
  }
  const result = formatQuery(query, "jsonlogic");
  // formatQuery returns false for empty; treat as true
  if (typeof result === "boolean") {
    return result;
  }
  if (typeof result === "object" && result !== null && Object.keys(result).length === 0) {
    return true;
  }
  return isJsonLogicExpression(result) ? result : true;
};

const isRuleGroupType = (value: unknown): value is RuleGroupType =>
  typeof value === "object" &&
  value !== null &&
  "combinator" in value &&
  "rules" in value &&
  Array.isArray(value.rules);

const isJsonLogicExpression = (value: unknown): value is JsonLogicExpression => {
  if (typeof value === "boolean") return true;
  if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
  return Object.values(value).every(isJsonLogicValue);
};

const isJsonLogicValue = (value: unknown): boolean =>
  value === null ||
  typeof value === "string" ||
  typeof value === "number" ||
  typeof value === "boolean" ||
  (Array.isArray(value)
    ? value.every(isJsonLogicValue)
    : typeof value === "object" && Object.values(value).every(isJsonLogicValue));

export const isRuleGroupSerializableToJsonLogic = (query: RuleGroupType): boolean => {
  if (query.rules.length === 0) {
    return true;
  }
  return formatQuery(query, "jsonlogic") !== false;
};

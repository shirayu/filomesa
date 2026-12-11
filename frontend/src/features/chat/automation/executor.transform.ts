import { createExecutionError } from "./executor.errors";
import { isJsonObject } from "./executor.shared";
import type { JsonObject, JsonValue, StepOutput } from "./types";

const REGEX_FLAGS_PATTERN = /^[dgimsuvy]*$/;
// Detect catastrophic backtracking patterns:
//   1. Nested quantifiers: (X+)+, (X*){n,} etc.
//   2. Alternation with repeated groups: (a|ab)+ etc.
//   3. Backreferences: \1, \2, ... — can cause exponential backtracking with (.+)\1 style patterns.
const NESTED_QUANTIFIER_PATTERN = /\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)[+*{]/;
const ALTERNATION_REPEAT_PATTERN = /\((?:[^()\\]|\\.)*\|(?:[^()\\]|\\.)*\)[+*{]/;
const BACKREFERENCE_PATTERN = /\\[1-9]/;

const assertRegexPatternSafe = (pattern: string): void => {
  if (
    NESTED_QUANTIFIER_PATTERN.test(pattern) ||
    ALTERNATION_REPEAT_PATTERN.test(pattern) ||
    BACKREFERENCE_PATTERN.test(pattern)
  ) {
    throw createExecutionError("step.transform.text regex pattern is not allowed", {
      field: "pattern",
    });
  }
};

const createSafeRegExp = (pattern: JsonValue, flags: JsonValue, fieldPrefix: string): RegExp => {
  if (typeof pattern !== "string" || pattern.length === 0) {
    throw createExecutionError(`${fieldPrefix} requires non-empty 'pattern'`, { field: `${fieldPrefix}.pattern` });
  }
  if (flags !== undefined && typeof flags !== "string") {
    throw createExecutionError(`${fieldPrefix} flags must be a string`, { field: `${fieldPrefix}.flags` });
  }
  if (typeof flags === "string" && !REGEX_FLAGS_PATTERN.test(flags)) {
    throw createExecutionError(`${fieldPrefix} flags are invalid`, { field: `${fieldPrefix}.flags` });
  }
  assertRegexPatternSafe(pattern);
  try {
    return new RegExp(pattern, typeof flags === "string" ? flags : undefined);
  } catch {
    throw createExecutionError(`${fieldPrefix} regex is invalid`, { field: `${fieldPrefix}.pattern` });
  }
};

const parseTransformOperations = (params: JsonObject): JsonObject[] => {
  if (!Array.isArray(params.operations) || params.operations.length === 0) {
    throw createExecutionError("step.transform.text requires non-empty 'operations'", { field: "operations" });
  }
  return params.operations.map((operationValue, index) => {
    if (!isJsonObject(operationValue)) {
      throw createExecutionError("step.transform.text operations must contain objects", {
        field: `operations.${index}`,
      });
    }
    return operationValue;
  });
};

const executeRegexExtractOperation = (operation: JsonObject, text: string, index: number): string => {
  const regex = createSafeRegExp(operation.pattern, operation.flags, `operations.${index}`);
  const group = operation.group;
  if (group !== undefined && (!Number.isInteger(group) || typeof group !== "number" || group < 0)) {
    throw createExecutionError("step.transform.text regex_extract group must be a non-negative integer", {
      field: `operations.${index}.group`,
    });
  }
  const match = regex.exec(text);
  if (match) {
    return match[typeof group === "number" ? group : 0] ?? "";
  }
  if (typeof operation.fallback === "string") {
    return operation.fallback;
  }
  throw createExecutionError("step.transform.text regex_extract did not match and has no fallback", {
    field: `operations.${index}.pattern`,
  });
};

const executeRegexReplaceOperation = (operation: JsonObject, text: string, index: number): string => {
  const regex = createSafeRegExp(operation.pattern, operation.flags, `operations.${index}`);
  if (typeof operation.replacement !== "string") {
    throw createExecutionError("step.transform.text regex_replace requires string 'replacement'", {
      field: `operations.${index}.replacement`,
    });
  }
  return text.replace(regex, operation.replacement);
};

const executeTakePrefixOperation = (operation: JsonObject, text: string, index: number): string => {
  const maxChars = operation.max_chars;
  if (!Number.isInteger(maxChars) || typeof maxChars !== "number" || maxChars <= 0) {
    throw createExecutionError("step.transform.text take_prefix requires positive integer 'max_chars'", {
      field: `operations.${index}.max_chars`,
    });
  }
  return text.slice(0, maxChars);
};

const applyTransformOperation = (operation: JsonObject, text: string, index: number): string => {
  const type = operation.type;
  if (typeof type !== "string") {
    throw createExecutionError("step.transform.text operation requires 'type'", {
      field: `operations.${index}.type`,
    });
  }
  if (type === "regex_extract") {
    return executeRegexExtractOperation(operation, text, index);
  }
  if (type === "regex_replace") {
    return executeRegexReplaceOperation(operation, text, index);
  }
  if (type === "take_prefix") {
    return executeTakePrefixOperation(operation, text, index);
  }
  throw createExecutionError("step.transform.text operation type is unsupported", {
    field: `operations.${index}.type`,
    operation_type: type,
  });
};

export const executeTransformTextStep = (params: JsonObject): StepOutput<JsonObject> => {
  const inputText = params.input;
  if (typeof inputText !== "string" || inputText.length === 0) {
    throw createExecutionError("step.transform.text requires non-empty 'input'", { field: "input" });
  }

  const operations = parseTransformOperations(params);
  const text = operations.reduce(
    (current, operation, index) => applyTransformOperation(operation, current, index),
    inputText,
  );

  return {
    patch: {},
    result: { text },
    control: "continue",
  };
};

const LINE_SPLIT_PATTERN = /\r\n|\n|\r/;

export const executeTransformTextListStep = (params: JsonObject): StepOutput<JsonObject> => {
  const inputText = params.input;
  if (typeof inputText !== "string" || inputText.length === 0) {
    throw createExecutionError("step.transform.text_list requires non-empty 'input'", { field: "input" });
  }

  if (params.split !== "lines") {
    throw createExecutionError("step.transform.text_list requires split='lines'", { field: "split" });
  }

  const trim = typeof params.trim === "boolean" ? params.trim : true;
  const dropEmpty = typeof params.drop_empty === "boolean" ? params.drop_empty : true;
  const maxItems = params.max_items;
  if (maxItems !== undefined && (!Number.isInteger(maxItems) || typeof maxItems !== "number" || maxItems <= 0)) {
    throw createExecutionError("step.transform.text_list max_items must be a positive integer", {
      field: "max_items",
    });
  }

  let items = inputText.split(LINE_SPLIT_PATTERN).map((item) => (trim ? item.trim() : item));
  if (dropEmpty) {
    items = items.filter((item) => item.length > 0);
  }
  if (typeof maxItems === "number") {
    items = items.slice(0, maxItems);
  }
  if (items.length === 0) {
    throw createExecutionError("step.transform.text_list produced no items", { field: "input" });
  }

  return {
    patch: {},
    result: { items },
    control: "continue",
  };
};

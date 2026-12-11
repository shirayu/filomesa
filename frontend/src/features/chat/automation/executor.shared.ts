import { createExecutionError } from "./executor.errors";
import type { JsonObject, JsonValue, StepInput } from "./types";

export const ALLOWED_VAR_NAMESPACES = ["event", "vars", "step_result", "inputs"] as const;
export type AllowedVarNamespace = (typeof ALLOWED_VAR_NAMESPACES)[number];

const isAllowedVarNamespace = (value: string): value is AllowedVarNamespace =>
  ALLOWED_VAR_NAMESPACES.some((candidate) => candidate === value);

export interface JsonPathErrorFactory {
  invalidPath: (path: string) => Error;
  disallowedNamespace: (path: string, namespace: string) => Error;
  unresolvable: (path: string, failedKey?: string) => Error;
}

const ARRAY_INDEX_PATTERN = /^\[(-?\d+)\]$/;

const resolveSegment = (
  current: JsonValue | undefined,
  segment: string,
  path: string,
  errors: JsonPathErrorFactory,
): JsonValue => {
  const arrayMatch = ARRAY_INDEX_PATTERN.exec(segment);
  if (arrayMatch) {
    if (!Array.isArray(current)) {
      throw errors.unresolvable(path, segment);
    }
    const raw = Number.parseInt(arrayMatch[1], 10);
    const index = raw < 0 ? current.length + raw : raw;
    if (index < 0 || index >= current.length) {
      throw errors.unresolvable(path, segment);
    }
    const value = current[index];
    if (value === undefined) {
      throw errors.unresolvable(path, segment);
    }
    return value;
  }
  if (!isJsonObject(current) || !(segment in current)) {
    throw errors.unresolvable(path, segment);
  }
  const value = current[segment];
  if (value === undefined) {
    throw errors.unresolvable(path, segment);
  }
  return value;
};

/**
 * Resolves a path against the event/vars/step_result namespaces of a StepInput.
 *
 * Supports dot-separated object keys (e.g. "event.chat.model") and bracketed
 * array indices including negative indices (e.g. "event.request.messages[-1].text_content").
 *
 * Callers supply an `errors` factory so that error messages and types remain
 * specific to each call site (executor vs. templating).
 */
export const resolveJsonPathValue = (path: string, input: StepInput, errors: JsonPathErrorFactory): JsonValue => {
  // Split on "." but treat "[n]" as its own segment by normalising first.
  // e.g. "event.request.messages[-1].text_content" -> ["event","request","messages","[-1]","text_content"]
  const rawSegments = path
    .replace(/\[(-?\d+)\]/g, ".[$1]")
    .split(".")
    .map((s) => s.trim());
  if (rawSegments.length === 0 || rawSegments.some((s) => s.length === 0)) {
    throw errors.invalidPath(path);
  }

  const [root, ...nested] = rawSegments;
  if (!isAllowedVarNamespace(root)) {
    throw errors.disallowedNamespace(path, root);
  }

  let current: JsonValue | undefined;
  if (root === "event") {
    current = input.event;
  } else if (root === "inputs") {
    current = input.inputs ?? {};
  } else if (root === "vars") {
    current = input.vars;
  } else {
    current = input.step_result;
  }

  for (const segment of nested) {
    current = resolveSegment(current, segment, path, errors);
  }

  if (current === undefined) {
    throw errors.unresolvable(path);
  }

  return current;
};

const isJsonValue = (value: unknown): value is JsonValue => {
  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return true;
  }
  if (Array.isArray(value)) {
    return value.every(isJsonValue);
  }
  return value !== null && typeof value === "object" && Object.values(value).every(isJsonValue);
};

export const isJsonObject = (value: unknown): value is JsonObject =>
  value !== null && typeof value === "object" && !Array.isArray(value) && Object.values(value).every(isJsonValue);

export const toJsonValue = (value: unknown): JsonValue | undefined => {
  if (value === null || typeof value === "string" || typeof value === "number" || typeof value === "boolean") {
    return value;
  }

  if (Array.isArray(value)) {
    const converted = value.map((item) => toJsonValue(item)).filter((item): item is JsonValue => item !== undefined);
    return converted;
  }

  if (typeof value === "object") {
    const result: JsonObject = {};
    for (const [key, item] of Object.entries(value)) {
      const converted = toJsonValue(item);
      if (converted !== undefined) {
        result[key] = converted;
      }
    }
    return result;
  }

  return undefined;
};

export const toJsonObject = (value: unknown, fieldName: string): JsonObject => {
  const converted = toJsonValue(value);
  if (!converted || !isJsonObject(converted)) {
    throw createExecutionError(`step params '${fieldName}' must be an object`, { field: fieldName });
  }
  return converted;
};

/**
 * Asserts that a value is a JsonObject at runtime and returns it typed as one.
 * Use this instead of `as unknown as JsonObject` when the value is structurally
 * compatible but TypeScript's type system cannot verify it statically.
 */
export const assertJsonObject = (value: unknown, label: string): JsonObject => {
  if (!isJsonObject(value)) {
    throw new TypeError(`Expected a JsonObject for '${label}', got ${typeof value}`);
  }
  return value;
};

export const deepMergeJsonObject = (base: JsonObject, patch: JsonObject): JsonObject => {
  const result: JsonObject = { ...base };
  for (const [key, patchValue] of Object.entries(patch)) {
    const current = result[key];
    if (isJsonObject(current) && isJsonObject(patchValue)) {
      result[key] = deepMergeJsonObject(current, patchValue);
      continue;
    }
    result[key] = patchValue;
  }
  return result;
};

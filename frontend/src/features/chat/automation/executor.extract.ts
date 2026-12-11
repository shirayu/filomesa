import { createExecutionError } from "./executor.errors";
import { isJsonObject } from "./executor.shared";
import type { JsonObject, JsonValue, StepOutput } from "./types";

const extractByPath = (input: JsonValue, segments: string[], originalPath: string): JsonValue => {
  let current: JsonValue = input;
  for (const segment of segments) {
    if (!isJsonObject(current) || !(segment in current)) {
      throw createExecutionError("step.extract.json_path path could not be resolved", {
        path: originalPath,
        failed_key: segment,
      });
    }
    current = current[segment];
  }
  return current;
};

export const executeExtractJsonPathStep = (params: JsonObject): StepOutput<JsonObject> => {
  const path = params.path;
  if (typeof path !== "string" || path.trim().length === 0) {
    throw createExecutionError("step.extract.json_path requires non-empty 'path'", { field: "path" });
  }

  const segments = path.split(".").map((s) => s.trim());
  if (segments.some((s) => s.length === 0)) {
    throw createExecutionError("step.extract.json_path 'path' must not contain empty segments", { field: "path" });
  }

  if (!Object.hasOwn(params, "input")) {
    throw createExecutionError("step.extract.json_path requires 'input'", { field: "input" });
  }

  const value = extractByPath(params.input, segments, path);

  return {
    patch: {},
    result: { value },
    control: "continue",
  };
};

import { normalizeRowsValue } from "./inputValidation";
import type { JsonObject, JsonValue, WorkflowDefinition } from "./types";

const isValidOverride = (
  definition: NonNullable<WorkflowDefinition["inputs"]>[string],
  value: unknown,
): value is JsonValue => {
  if (definition.type === "rows") {
    return normalizeRowsValue(
      value,
      definition.columns.map((column) => column.name),
      definition.columns,
    ).valid;
  }
  if (definition.type === "boolean") return typeof value === "boolean";
  if (typeof value !== "string") return false;
  if (definition.type === "select") return definition.options.some((option) => option.value === value);
  if (value.length > definition.max_length) return false;
  return definition.type !== "text" || (!value.includes("\r") && !value.includes("\n"));
};

export const resolveWorkflowInputValues = (workflow: WorkflowDefinition, overrides: JsonObject = {}): JsonObject => {
  const definitions = workflow.inputs ?? {};
  const resolved: Record<string, JsonValue> = {};
  const resolving = new Set<string>();

  const resolve = (name: string): JsonValue => {
    const definition = definitions[name];
    if (!definition) return "";
    if (Object.hasOwn(resolved, name)) return resolved[name];
    if (resolving.has(name)) return definition.default;
    resolving.add(name);

    const condition = definition.visible_if;
    const visible =
      !condition || (definitions[condition.input]?.type === "select" && resolve(condition.input) === condition.equals);
    const override = overrides[name];
    const candidate = visible && isValidOverride(definition, override) ? override : definition.default;
    const value =
      definition.type === "rows"
        ? normalizeRowsValue(
            candidate,
            definition.columns.map((column) => column.name),
            definition.columns,
          ).value
        : candidate;
    resolving.delete(name);
    resolved[name] = value;
    return value;
  };

  for (const name of Object.keys(definitions)) resolve(name);
  return resolved satisfies JsonObject;
};

export const assertWorkflowInputValuesValid = (workflow: WorkflowDefinition): void => {
  for (const [name, definition] of Object.entries(workflow.inputs ?? {})) {
    if (definition.type !== "rows") continue;
    const result = normalizeRowsValue(
      definition.default,
      definition.columns.map((column) => column.name),
      definition.columns,
    );
    if (!result.valid) throw new Error(`workflow input '${name}' has an incomplete required row`);
  }
};

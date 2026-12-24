import { JSON_SCHEMA_TYPE } from "@/types/api/contracts.gen";
import type { ResponseFormatJsonObject, ResponseFormatJsonSchema } from "@/types/api/types.gen";
import { zResponseFormatJsonSchema } from "@/types/api/zod.gen";

/**
 * Composer-side structured output selection. `response_format` is not a member of the
 * ChatParameterKey vocabulary (numeric, with model recommendations); it is a session-scoped
 * override composed into the effective ChatParams, like reasoning effort.
 */
export const STRUCTURED_OUTPUT_MODE = {
  DEFAULT: "default",
  JSON_OBJECT: "json_object",
  JSON_SCHEMA: "json_schema",
} as const;

export type StructuredOutputMode = (typeof STRUCTURED_OUTPUT_MODE)[keyof typeof STRUCTURED_OUTPUT_MODE];

/** Fixed schema name sent with every json_schema request (contract owned by the backend task). */
const STRUCTURED_OUTPUT_SCHEMA_NAME = "response";

export type StructuredOutputDraft = {
  mode: StructuredOutputMode;
  schemaText: string;
};

export type StructuredOutputInvalidReason = "schemaEmpty" | "schemaNotJson" | "schemaNotObject" | "schemaInvalid";

export type StructuredOutputResolution =
  | { status: "ok"; responseFormat: ResponseFormatJsonObject | ResponseFormatJsonSchema | null }
  | { status: "invalid"; reason: StructuredOutputInvalidReason };

export const INITIAL_STRUCTURED_OUTPUT_DRAFT: StructuredOutputDraft = {
  mode: STRUCTURED_OUTPUT_MODE.DEFAULT,
  schemaText: "",
};

const resolveJsonSchema = (schemaText: string): StructuredOutputResolution => {
  if (schemaText.trim() === "") return { status: "invalid", reason: "schemaEmpty" };
  let parsed: unknown;
  try {
    parsed = JSON.parse(schemaText);
  } catch {
    return { status: "invalid", reason: "schemaNotJson" };
  }
  const candidate = {
    type: STRUCTURED_OUTPUT_MODE.JSON_SCHEMA,
    json_schema: { name: STRUCTURED_OUTPUT_SCHEMA_NAME, schema: parsed },
  };
  // The generated contract accepts only a plain object as the schema body (no arrays, scalars, null).
  const checked = zResponseFormatJsonSchema.safeParse(candidate);
  if (!checked.success) return { status: "invalid", reason: "schemaNotObject" };
  if (!isSupportedSchema(checked.data.json_schema.schema)) return { status: "invalid", reason: "schemaInvalid" };
  return { status: "ok", responseFormat: checked.data };
};

const isSupportedSchema = (value: unknown): boolean => {
  if (typeof value === "boolean") return true;
  if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
  const schema = value as Record<string, unknown>;
  return (
    hasSupportedSchemaType(schema.type) &&
    hasSupportedSchemaProperties(schema.properties) &&
    (!Object.hasOwn(schema, "items") || isSupportedSchema(schema.items)) &&
    hasSupportedSchemaAlternatives(schema.anyOf)
  );
};

const hasSupportedSchemaType = (value: unknown): boolean => {
  if (value === undefined) return true;
  const types = Array.isArray(value) ? value : [value];
  return types.length > 0 && types.every((type) => typeof type === "string" && JSON_SCHEMA_TYPE_VALUES.has(type));
};

const hasSupportedSchemaProperties = (value: unknown): boolean => {
  if (value === undefined) return true;
  if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
  return Object.values(value).every(isSupportedSchema);
};

const hasSupportedSchemaAlternatives = (value: unknown): boolean => {
  if (value === undefined) return true;
  return Array.isArray(value) && value.length > 0 && value.every(isSupportedSchema);
};

const JSON_SCHEMA_TYPE_VALUES = new Set<string>(Object.values(JSON_SCHEMA_TYPE));

/** Default sends no response_format; invalid input never degrades to a plain generation. */
export const resolveStructuredOutput = (draft: StructuredOutputDraft): StructuredOutputResolution => {
  switch (draft.mode) {
    case STRUCTURED_OUTPUT_MODE.DEFAULT:
      return { status: "ok", responseFormat: null };
    case STRUCTURED_OUTPUT_MODE.JSON_OBJECT:
      return { status: "ok", responseFormat: { type: "json_object" } };
    case STRUCTURED_OUTPUT_MODE.JSON_SCHEMA:
      return resolveJsonSchema(draft.schemaText);
  }
};

/** True for a response_format that constrains output to JSON (anything but absent or `text`). */
export const isStructuredResponseFormat = (responseFormat: { type: string } | null | undefined): boolean =>
  responseFormat?.type === STRUCTURED_OUTPUT_MODE.JSON_OBJECT ||
  responseFormat?.type === STRUCTURED_OUTPUT_MODE.JSON_SCHEMA;

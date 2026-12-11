import { isRecord, type JsonObject, type SchemaNode } from "./policy-contract";

const pathText = (parts: readonly (string | number)[]): string =>
  parts.length === 0 ? "$" : `$${parts.map((part) => (typeof part === "number" ? `[${part}]` : `.${part}`)).join("")}`;

const schemaRef = (schema: SchemaNode, root: SchemaNode): SchemaNode | undefined => {
  const reference = schema.$ref;
  if (typeof reference !== "string" || !reference.startsWith("#/$defs/")) return schema;
  const definitions = root.$defs;
  if (!isRecord(definitions)) return undefined;
  const definition = definitions[reference.slice("#/$defs/".length)];
  return isRecord(definition) ? definition : undefined;
};

const typeMatches = (value: unknown, type: string): boolean => {
  if (type === "object") return isRecord(value);
  if (type === "array") return Array.isArray(value);
  if (type === "string") return typeof value === "string";
  if (type === "integer") return typeof value === "number" && Number.isInteger(value);
  if (type === "number") return typeof value === "number" && Number.isFinite(value);
  if (type === "boolean") return typeof value === "boolean";
  return false;
};

const validateScalarSchema = (
  value: unknown,
  schema: SchemaNode,
  parts: readonly (string | number)[],
  problems: string[],
): void => {
  if (typeof value === "string") {
    if (typeof schema.minLength === "number" && value.length < schema.minLength) {
      problems.push(`${pathText(parts)} is shorter than the Pydantic minimum length`);
    }
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (typeof schema.pattern === "string" && !new RegExp(schema.pattern).test(value)) {
      problems.push(`${pathText(parts)} does not match the Pydantic pattern`);
    }
  }
  if (typeof value === "number" && typeof schema.minimum === "number" && value < schema.minimum) {
    problems.push(`${pathText(parts)} is below the Pydantic minimum`);
  }
};

const validateSchema = (
  value: unknown,
  originalSchema: SchemaNode,
  parts: readonly (string | number)[],
  root: SchemaNode,
  problems: string[],
): void => {
  const schema = schemaRef(originalSchema, root);
  if (!schema) {
    problems.push(`${pathText(parts)} references an unknown Pydantic schema definition`);
    return;
  }

  const enumValues = schema.enum;
  if (Array.isArray(enumValues) && !enumValues.some((candidate) => Object.is(candidate, value))) {
    problems.push(`${pathText(parts)} is outside the Pydantic enum vocabulary`);
  }

  const type = schema.type;
  if (typeof type === "string" && !typeMatches(value, type)) {
    problems.push(`${pathText(parts)} must be a ${type}`);
    return;
  }
  validateScalarSchema(value, schema, parts, problems);
  if (Array.isArray(value)) validateArraySchema(value, schema, parts, root, problems);
  if (isRecord(value)) validateObjectSchema(value, schema, parts, root, problems);
};

const validateArraySchema = (
  value: readonly unknown[],
  schema: SchemaNode,
  parts: readonly (string | number)[],
  root: SchemaNode,
  problems: string[],
): void => {
  if (typeof schema.minItems === "number" && value.length < schema.minItems) {
    problems.push(`${pathText(parts)} has fewer items than the Pydantic minimum`);
  }
  const itemSchema = isRecord(schema.items) ? schema.items : undefined;
  if (!itemSchema) return;
  value.forEach((item, index) => {
    validateSchema(item, itemSchema, [...parts, index], root, problems);
  });
};

const validateObjectProperties = (
  value: JsonObject,
  schema: SchemaNode,
  parts: readonly (string | number)[],
  root: SchemaNode,
  problems: string[],
): void => {
  const properties = isRecord(schema.properties) ? schema.properties : {};
  const required = Array.isArray(schema.required)
    ? schema.required.filter((key): key is string => typeof key === "string")
    : [];
  for (const key of required) {
    if (!(key in value)) problems.push(`${pathText([...parts, key])} is required by the Pydantic model`);
  }
  for (const [key, childSchema] of Object.entries(properties)) {
    if (key in value && isRecord(childSchema)) validateSchema(value[key], childSchema, [...parts, key], root, problems);
  }
};

const validatePropertyNames = (
  value: JsonObject,
  schema: SchemaNode,
  parts: readonly (string | number)[],
  root: SchemaNode,
  problems: string[],
): void => {
  if (schema.propertyNames === undefined) return;
  if (!isRecord(schema.propertyNames)) {
    problems.push(`${pathText(parts)} has a malformed Pydantic propertyNames schema`);
    return;
  }
  for (const key of Object.keys(value)) {
    validateSchema(key, schema.propertyNames, [...parts, key], root, problems);
  }
};

const validateAdditionalProperties = (
  value: JsonObject,
  schema: SchemaNode,
  parts: readonly (string | number)[],
  root: SchemaNode,
  problems: string[],
): void => {
  const properties = isRecord(schema.properties) ? schema.properties : {};
  const patternProperties = isRecord(schema.patternProperties) ? schema.patternProperties : {};
  const additionalProperties = schema.additionalProperties;
  for (const [key, child] of Object.entries(value)) {
    if (key in properties) continue;
    // regex: justified - parses repository source for repository analysis or contract tooling
    const matchingPattern = Object.entries(patternProperties).find(([pattern]) => new RegExp(pattern).test(key));
    if (matchingPattern && isRecord(matchingPattern[1])) {
      validateSchema(child, matchingPattern[1], [...parts, key], root, problems);
    } else if (additionalProperties === false) {
      problems.push(`${pathText([...parts, key])} is an extra Pydantic-forbidden field`);
    } else if (isRecord(additionalProperties)) {
      validateSchema(child, additionalProperties, [...parts, key], root, problems);
    }
  }
};

const validateObjectSchema = (
  value: JsonObject,
  schema: SchemaNode,
  parts: readonly (string | number)[],
  root: SchemaNode,
  problems: string[],
): void => {
  validateObjectProperties(value, schema, parts, root, problems);
  validatePropertyNames(value, schema, parts, root, problems);
  validateAdditionalProperties(value, schema, parts, root, problems);
};

export const validatePolicySchema = (value: unknown, schema: SchemaNode, problems: string[]): void => {
  validateSchema(value, schema, [], schema, problems);
};

import fs from "node:fs";

type JsonSchema = {
  "x-brand"?: string;
  anyOf?: JsonSchema[];
  items?: JsonSchema;
  type?: string;
  $ref?: string;
  [key: string]: unknown;
};

type OpenApiOperation = {
  operationId?: string;
  parameters?: Array<{ name: string; in: string; schema?: JsonSchema }>;
};

type OpenApiDocument = {
  components?: { schemas?: Record<string, { properties?: Record<string, JsonSchema> }> };
  paths?: Record<string, Record<string, OpenApiOperation>>;
};

/** The brand tagged onto a leaf node by `scripts/generate/openapi/inject_brand_tags.py`, or the brand
 * on the first non-null `anyOf` branch (nullable fields wrap the leaf in `anyOf`). */
const leafBrand = (schema: JsonSchema | undefined): string | undefined => {
  if (!schema) return undefined;
  if (schema["x-brand"]) return schema["x-brand"];
  if (schema.anyOf) {
    for (const branch of schema.anyOf) {
      if (branch.type !== "null") {
        const brand = leafBrand(branch);
        if (brand) return brand;
      }
    }
  }
  if (schema.type === "array" && schema.items) return leafBrand(schema.items);
  return undefined;
};

/** PascalCase-joins the `_`-separated segments of a FastAPI-generated `operationId`,
 * matching `@hey-api/openapi-ts`'s own name derivation (verified against real output:
 * `get_chat_history_api_sessions__session_id__get` -> `GetChatHistoryApiSessionsSessionIdGet`). */
export const pascalCaseOperationId = (operationId: string): string =>
  operationId
    .split("_")
    .filter((segment) => segment.length > 0)
    .map((segment) => segment[0].toUpperCase() + segment.slice(1))
    .join("");

export type OpenApiBrandMaps = {
  /** `{SchemaName}.{fieldName}` -> brand type name. */
  schemaProperties: Map<string, string>;
  /** `{PascalCaseOperationId}.{parameterName}` -> brand type name for path/query operation parameters. */
  pathParameters: Map<string, string>;
};

// No lint scans the committed types.gen.ts/zod.gen.ts for brand-injection drift: brand
// application (inject-brand-tags.py -> this module's derivation logic -> brand-openapi-
// types.ts/brand-openapi-zod.ts) runs as a generation step inside build:setup:generate:api,
// which fully regenerates and overwrites both files every time, so there is no path where a
// stale/partial brand annotation survives a normal build. The derivation logic itself is
// covered directly by unit tests in this directory instead of by re-scanning the generated
// output, to avoid a second, independently-drifting implementation of "what should be branded."
const DERIVED_SCHEMA_SUFFIXES = ["InputWritable", "OutputWritable", "Writable"] as const;

// FastAPI names one model used in both request and response positions as `Model-Input` /
// `Model-Output`; @hey-api/openapi-ts strips the dash when deriving TypeScript declaration
// names, so brand lookup normalizes dashes away before comparing schema names.
const normalizeSchemaName = (name: string): string => name.replaceAll("-", "").toLowerCase();

const derivedSchemaBaseName = (schemaName: string, schemaProperties: Map<string, string>): string | undefined => {
  for (const suffix of DERIVED_SCHEMA_SUFFIXES) {
    if (!schemaName.endsWith(suffix)) continue;
    const baseName = schemaName.slice(0, -suffix.length);
    for (const key of schemaProperties.keys()) {
      if (key.startsWith(`${baseName}.`) || key.startsWith(`${baseName}-`)) return baseName;
    }
  }
  return undefined;
};

export const schemaPropertyBrand = (
  brandMaps: Pick<OpenApiBrandMaps, "schemaProperties">,
  schemaName: string,
  propertyName: string,
): string | undefined => {
  const direct = brandMaps.schemaProperties.get(`${schemaName}.${propertyName}`);
  if (direct) return direct;
  const casefoldedMatches = new Set<string>();
  const normalizedName = normalizeSchemaName(schemaName);
  for (const [key, brand] of brandMaps.schemaProperties) {
    const [candidateSchemaName, candidatePropertyName] = key.split(".");
    if (
      candidateSchemaName &&
      normalizeSchemaName(candidateSchemaName) === normalizedName &&
      candidatePropertyName === propertyName
    ) {
      casefoldedMatches.add(brand);
    }
  }
  if (casefoldedMatches.size === 1) return [...casefoldedMatches][0];
  const baseName = derivedSchemaBaseName(schemaName, brandMaps.schemaProperties);
  if (!baseName) return undefined;
  for (const candidate of [baseName, `${baseName}-Input`, `${baseName}-Output`]) {
    const brand = brandMaps.schemaProperties.get(`${candidate}.${propertyName}`);
    if (brand) return brand;
  }
  return undefined;
};

const collectSchemaProperties = (document: OpenApiDocument): Map<string, string> => {
  const schemaProperties = new Map<string, string>();
  for (const [schemaName, schema] of Object.entries(document.components?.schemas ?? {})) {
    for (const [fieldName, fieldSchema] of Object.entries(schema.properties ?? {})) {
      const brand = leafBrand(fieldSchema);
      if (brand) schemaProperties.set(`${schemaName}.${fieldName}`, brand);
    }
  }
  return schemaProperties;
};

const collectOperationPathParameters = (operation: OpenApiOperation, pathParameters: Map<string, string>): void => {
  if (!operation.operationId) return;
  const operationName = pascalCaseOperationId(operation.operationId);
  for (const parameter of operation.parameters ?? []) {
    if (parameter.in !== "path" && parameter.in !== "query") continue;
    const brand = leafBrand(parameter.schema);
    if (brand) pathParameters.set(`${operationName}.${parameter.name}`, brand);
  }
};

const collectPathParameters = (document: OpenApiDocument): Map<string, string> => {
  const pathParameters = new Map<string, string>();
  for (const pathItem of Object.values(document.paths ?? {})) {
    for (const operation of Object.values(pathItem)) {
      collectOperationPathParameters(operation, pathParameters);
    }
  }
  return pathParameters;
};

export const loadOpenApiBrandMaps = (openApiJsonPath: string): OpenApiBrandMaps => {
  const document: OpenApiDocument = JSON.parse(fs.readFileSync(openApiJsonPath, "utf8"));
  return {
    schemaProperties: collectSchemaProperties(document),
    pathParameters: collectPathParameters(document),
  };
};

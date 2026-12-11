export type JsonObject = { readonly [key: string]: unknown };
export type SchemaNode = JsonObject;

export type PolicyContract = {
  readonly artifact_version: number;
  readonly source_model: string;
  readonly schema: SchemaNode;
  readonly invariants: readonly JsonObject[];
};

export const isRecord = (value: unknown): value is JsonObject => typeof value === "object" && value !== null;

const canonicalJson = (value: unknown): unknown => {
  if (Array.isArray(value)) return value.map(canonicalJson);
  if (!isRecord(value)) return value;
  return Object.fromEntries(
    Object.entries(value)
      .sort(([left], [right]) => (left < right ? -1 : left > right ? 1 : 0))
      .map(([key, child]) => [key, canonicalJson(child)]),
  );
};

export const hasSameJsonValue = (left: unknown, right: unknown): boolean =>
  JSON.stringify(canonicalJson(left)) === JSON.stringify(canonicalJson(right));

const POLICY_CONTRACT_SOURCE_MODEL = "scripts.packages.semantic_types.models.SemanticTypesPolicy";
const SUPPORTED_SCHEMA_KEYWORDS = new Set([
  "$defs",
  "$ref",
  "additionalProperties",
  "default",
  "description",
  "enum",
  "items",
  "minItems",
  "minLength",
  "minimum",
  "pattern",
  "patternProperties",
  "properties",
  "propertyNames",
  "required",
  "title",
  "type",
]);
const SUPPORTED_INVARIANT_KINDS = new Set([
  "exact_keys",
  "forbid_uppercase_nested_values",
  "minimum_mapping_values",
  "non_blank_nested_values",
  "relation_references",
  "requires_contains",
  "unique_composite_values",
  "unique_nested_values",
  "unique_normalized_values",
  "unique_values",
  "unique_values_per_item",
]);

const isStringArray = (value: unknown): value is readonly string[] =>
  Array.isArray(value) && value.every((item) => typeof item === "string");

const schemaMapChildren = (value: unknown): readonly SchemaNode[] | undefined => {
  if (value === undefined) return [];
  if (!isRecord(value)) return undefined;
  const children = Object.values(value).filter(isRecord);
  return children.length === Object.keys(value).length ? children : undefined;
};

const schemaDirectChildren = (value: unknown): readonly SchemaNode[] | undefined => {
  if (value === undefined || typeof value === "boolean") return [];
  return isRecord(value) ? [value] : undefined;
};

const hasClosedSchemaKeywords = (schema: SchemaNode): boolean => {
  if (Object.keys(schema).some((key) => !SUPPORTED_SCHEMA_KEYWORDS.has(key))) return false;
  const mapChildren = [schema.$defs, schema.properties, schema.patternProperties].map(schemaMapChildren);
  const directChildren = [schema.items, schema.additionalProperties, schema.propertyNames].map(schemaDirectChildren);
  if ([...mapChildren, ...directChildren].some((children) => children === undefined)) return false;
  return [
    ...mapChildren.flatMap((children) => children ?? []),
    ...directChildren.flatMap((children) => children ?? []),
  ].every(hasClosedSchemaKeywords);
};

const hasClosedInvariantShape = (invariant: JsonObject): boolean => {
  const kind = invariant.kind;
  if (typeof kind !== "string" || !SUPPORTED_INVARIANT_KINDS.has(kind)) return false;
  if (kind === "relation_references") {
    return (
      isStringArray(invariant.paths) &&
      isStringArray(invariant.properties) &&
      typeof invariant.values_path === "string" &&
      typeof invariant.values_property === "string" &&
      isRecord(invariant.values_when) &&
      isRecord(invariant.values_contains)
    );
  }
  if (typeof invariant.path !== "string") return false;
  if (
    [
      "unique_values",
      "unique_nested_values",
      "unique_values_per_item",
      "forbid_uppercase_nested_values",
      "non_blank_nested_values",
    ].includes(kind)
  ) {
    return typeof invariant.property === "string";
  }
  if (kind === "exact_keys") return isStringArray(invariant.values);
  if (kind === "unique_composite_values") return isStringArray(invariant.properties);
  if (kind === "unique_normalized_values") return invariant.normalization === "trim_lower";
  if (kind === "minimum_mapping_values") return typeof invariant.minimum === "number";
  if (kind === "requires_contains") {
    return (
      isRecord(invariant.when) &&
      typeof invariant.when.property === "string" &&
      typeof invariant.property === "string" &&
      typeof invariant.value === "string"
    );
  }
  return false;
};

export const isPolicyContract = (value: unknown): value is PolicyContract =>
  isRecord(value) &&
  value.artifact_version === 1 &&
  value.source_model === POLICY_CONTRACT_SOURCE_MODEL &&
  isRecord(value.schema) &&
  value.schema.type === "object" &&
  isStringArray(value.schema.required) &&
  isRecord(value.schema.$defs) &&
  hasClosedSchemaKeywords(value.schema) &&
  Array.isArray(value.invariants) &&
  value.invariants.every((invariant) => isRecord(invariant) && hasClosedInvariantShape(invariant));

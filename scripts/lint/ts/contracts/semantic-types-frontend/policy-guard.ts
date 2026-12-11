import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import policyContract from "../../../../../config/schema/semantic-types-policy.gen.json";
import type { Policy } from "./candidates";
import { hasSameJsonValue, isPolicyContract, isRecord, type JsonObject, type PolicyContract } from "./policy-contract";
import { validatePolicySchema } from "./policy-schema";

export const POLICY_CONTRACT_PATH = "config/schema/semantic-types-policy.gen.json";
export const POLICY_CONTRACT_DIGEST_PATH = "config/schema/semantic-types-policy.gen.sha256";

export type PolicyValidation = {
  readonly policy?: Policy;
  readonly problems: readonly string[];
};

const DEFAULT_POLICY_CONTRACT: PolicyContract = policyContract;

const valueAt = (value: unknown, dottedPath: string): unknown => {
  let current = value;
  for (const part of dottedPath.split(".")) {
    if (!isRecord(current)) return undefined;
    current = current[part];
  }
  return current;
};

const itemsAt = (value: unknown, dottedPath: string): readonly JsonObject[] => {
  const item = valueAt(value, dottedPath);
  return Array.isArray(item) ? item.filter(isRecord) : [];
};

const invariantValue = (item: JsonObject, property: string): unknown => item[property];
const normalized = (value: unknown): unknown => (typeof value === "string" ? value.trim().toLowerCase() : value);
const effectiveValue = (item: JsonObject, property: string): unknown =>
  property === "enforcement_scope" && !(property in item)
    ? ["backend", "frontend"]
    : property === "frontend_enforcement" && !(property in item)
      ? "migrated_only"
      : item[property];
const matchesCondition = (item: JsonObject, condition: unknown): boolean =>
  isRecord(condition) &&
  typeof condition.property === "string" &&
  effectiveValue(item, condition.property) === condition.equals;

type InvariantHandler = (value: unknown, invariant: JsonObject, problems: string[]) => void;

const invariantPath = (invariant: JsonObject): string => (typeof invariant.path === "string" ? invariant.path : "");
const invariantItems = (value: unknown, invariant: JsonObject): readonly JsonObject[] =>
  itemsAt(value, invariantPath(invariant));
const stringValues = (value: unknown): readonly string[] =>
  Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];
const invariantProperties = (invariant: JsonObject): readonly string[] => stringValues(invariant.properties);
const invariantProperty = (invariant: JsonObject): string | undefined =>
  typeof invariant.property === "string" ? invariant.property : undefined;

const validateUnique = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const property = invariantProperty(invariant);
  if (!property) return;
  const items = invariantItems(value, invariant);
  const values =
    invariant.kind === "unique_values"
      ? items.map((item) => invariantValue(item, property))
      : items.flatMap((item) => (Array.isArray(item[property]) ? item[property] : []));
  const keys = values.map((item) => JSON.stringify(item));
  if (new Set(keys).size !== keys.length) problems.push(`${path}.${property} must be unique`);
};

const validateExactKeys = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const record = valueAt(value, path);
  const expected = stringValues(invariant.values);
  if (!isRecord(record) || JSON.stringify(Object.keys(record).sort()) !== JSON.stringify([...expected].sort())) {
    problems.push(`${path} must contain exactly the Pydantic required keys`);
  }
};

const validateUniqueComposite = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const keys = invariantItems(value, invariant).map((item) =>
    JSON.stringify(invariantProperties(invariant).map((property) => invariantValue(item, property))),
  );
  if (new Set(keys).size !== keys.length) problems.push(`${path} contains duplicate Pydantic composite entries`);
};

const validateUniqueNormalized = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const values = Array.isArray(valueAt(value, path)) ? stringValues(valueAt(value, path)).map(normalized) : [];
  if (new Set(values.map((item) => JSON.stringify(item))).size !== values.length) {
    problems.push(`${path} must be unique after normalization`);
  }
};

const validateUniquePerItem = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const property = invariantProperty(invariant);
  if (!property) return;
  if (
    invariantItems(value, invariant).some(
      (item) => Array.isArray(item[property]) && new Set(item[property]).size !== item[property].length,
    )
  ) {
    problems.push(`${path}.${property} must be unique per item`);
  }
};

const validateNestedValues = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const property = invariantProperty(invariant);
  if (!property) return;
  for (const item of invariantItems(value, invariant)) {
    const values = Array.isArray(item[property]) ? item[property] : [];
    const invalid =
      invariant.kind === "forbid_uppercase_nested_values"
        ? // regex: justified - parses repository source for repository analysis or contract tooling
          values.some((entry) => typeof entry === "string" && /[A-Z]/.test(entry))
        : values.some((entry) => typeof entry !== "string" || !entry.trim());
    if (invalid) {
      const reason =
        invariant.kind === "forbid_uppercase_nested_values"
          ? "must not contain uppercase values"
          : "must not contain blank values";
      problems.push(`${path}.${property} ${reason}`);
    }
  }
};

const validateMinimumMapping = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const record = valueAt(value, path);
  const minimum = typeof invariant.minimum === "number" ? invariant.minimum : 0;
  if (!isRecord(record) || Object.values(record).some((entry) => typeof entry !== "number" || entry < minimum)) {
    problems.push(`${path} contains a value below the Pydantic minimum`);
  }
};

const validateRequiresContains = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const path = invariantPath(invariant);
  const property = invariantProperty(invariant);
  if (!property) return;
  for (const item of invariantItems(value, invariant)) {
    const actual = effectiveValue(item, property);
    if (matchesCondition(item, invariant.when) && (!Array.isArray(actual) || !actual.includes(invariant.value))) {
      problems.push(`${path}.${property} violates a Pydantic cross-field invariant`);
    }
  }
};

const allowedRelationTypes = (value: unknown, invariant: JsonObject): ReadonlySet<string> => {
  const allowed = new Set<string>();
  for (const item of itemsAt(value, String(invariant.values_path))) {
    if (!matchesCondition(item, invariant.values_when)) continue;
    const contains = invariant.values_contains;
    if (isRecord(contains) && typeof contains.property === "string") {
      const values = effectiveValue(item, contains.property);
      if (!Array.isArray(values) || !values.includes(contains.value)) continue;
    }
    const typeName = item[String(invariant.values_property)];
    if (typeof typeName === "string") allowed.add(typeName);
  }
  return allowed;
};

const validateRelationReferences = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const allowed = allowedRelationTypes(value, invariant);
  for (const relationPath of stringValues(invariant.paths)) {
    for (const relation of itemsAt(value, relationPath)) {
      if (
        invariantProperties(invariant).some(
          (property) => typeof relation[property] !== "string" || !allowed.has(relation[property]),
        )
      ) {
        problems.push(`${relationPath} references an unknown frontend semantic type`);
      }
    }
  }
};

const invariantHandlers: Readonly<Record<string, InvariantHandler>> = {
  unique_values: validateUnique,
  unique_nested_values: validateUnique,
  exact_keys: validateExactKeys,
  unique_composite_values: validateUniqueComposite,
  unique_normalized_values: validateUniqueNormalized,
  unique_values_per_item: validateUniquePerItem,
  forbid_uppercase_nested_values: validateNestedValues,
  non_blank_nested_values: validateNestedValues,
  minimum_mapping_values: validateMinimumMapping,
  requires_contains: validateRequiresContains,
  relation_references: validateRelationReferences,
};

const validateInvariant = (value: unknown, invariant: JsonObject, problems: string[]): void => {
  const kind = typeof invariant.kind === "string" ? invariant.kind : undefined;
  if (!kind) {
    problems.push("policy contract invariant is missing its kind");
    return;
  }
  const handler = invariantHandlers[kind];
  if (!handler) {
    problems.push(`policy contract invariant kind ${kind} is unsupported`);
    return;
  }
  if (!invariant.path && kind !== "relation_references") {
    problems.push(`policy contract invariant ${kind} is missing its path`);
    return;
  }
  handler(value, invariant, problems);
};

const isPolicyShape = (value: unknown): value is Policy =>
  isRecord(value) &&
  Array.isArray(value.unregistered_id_matchers) &&
  Array.isArray(value.excluded_name_matchers) &&
  isRecord(value.exemption_reasons) &&
  Array.isArray(value.identifiers) &&
  Array.isArray(value.forbidden_frontend_casts) &&
  Array.isArray(value.forbidden_frontend_comparisons) &&
  isRecord(value.frontend_exemption_budget) &&
  isRecord(value.frontend_exemption_budget.by_reason);

export const validateSemanticTypesPolicy = (
  value: unknown,
  contract: PolicyContract = DEFAULT_POLICY_CONTRACT,
): PolicyValidation => {
  const problems: string[] = [];
  validatePolicySchema(value, contract.schema, problems);
  for (const invariant of contract.invariants) validateInvariant(value, invariant, problems);
  const usable = isPolicyShape(value);
  return problems.length > 0 || !usable
    ? { problems: [...problems, ...(!usable ? ["policy shape is not usable by the TypeScript scanner"] : [])] }
    : { policy: value, problems: [] };
};

export const loadSemanticTypesPolicy = (rootDir: string): Policy => {
  const policyPath = path.join(rootDir, "config/policy/semantic-types.json");
  const contractPath = path.join(rootDir, POLICY_CONTRACT_PATH);
  const digestPath = path.join(rootDir, POLICY_CONTRACT_DIGEST_PATH);
  const value: unknown = JSON.parse(fs.readFileSync(policyPath, "utf8"));
  const contractText = fs.readFileSync(contractPath, "utf8");
  const expectedDigest = fs.readFileSync(digestPath, "utf8").trim();
  const actualDigest = createHash("sha256").update(contractText, "utf8").digest("hex");
  if (expectedDigest !== actualDigest) throw new Error("semantic policy contract artifact integrity mismatch");
  const contractValue: unknown = JSON.parse(contractText);
  if (!isPolicyContract(contractValue)) throw new Error("semantic policy contract artifact is malformed");
  if (!hasSameJsonValue(contractValue, DEFAULT_POLICY_CONTRACT)) {
    throw new Error("semantic policy contract artifact does not match the bundled contract");
  }
  const validation = validateSemanticTypesPolicy(value, contractValue);
  if (validation.policy) return validation.policy;
  throw new Error(validation.problems.join("; "));
};

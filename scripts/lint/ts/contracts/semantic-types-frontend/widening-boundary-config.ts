import path from "node:path";
import { boundarySelectorIdentityKey, formatBoundarySelectorIdentity } from "./widening-boundary-identity";

export interface BoundaryReasonPolicy {
  readonly minimum_length: number;
  readonly forbidden_terms: readonly string[];
}

interface BoundarySelectorBase {
  readonly source_file: string;
  readonly reason: string;
}

export interface FunctionParameterBoundarySelector extends BoundarySelectorBase {
  readonly kind: "function_parameter";
  readonly declaration_name: string;
  readonly parameter_name: string;
}

export interface ObjectPropertyBoundarySelector extends BoundarySelectorBase {
  readonly kind: "object_property";
  readonly owner_type_name: string;
  readonly property_name: string;
}

export interface JsxPropBoundarySelector extends BoundarySelectorBase {
  readonly kind: "jsx_prop";
  readonly component_name: string;
  readonly prop_name: string;
}

export type RuntimeBoundarySelector =
  | FunctionParameterBoundarySelector
  | ObjectPropertyBoundarySelector
  | JsxPropBoundarySelector;

export interface ClosedContractWideningConfig {
  readonly schema_version: 1;
  readonly diagnostic_codes: {
    readonly CCW000: string;
  };
  readonly boundaries: readonly RuntimeBoundarySelector[];
  readonly exemption_reasons: BoundaryReasonPolicy;
}

export interface ConfigValidationResult {
  readonly config?: ClosedContractWideningConfig;
  readonly problems: readonly string[];
}

type JsonRecord = Record<string, unknown>;

const isRecord = (value: unknown): value is JsonRecord =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const checkKeys = (value: JsonRecord, allowed: readonly string[], owner: string, problems: string[]): void => {
  const allowedKeys = new Set(allowed);
  for (const key of Object.keys(value)) {
    if (!allowedKeys.has(key)) problems.push(`${owner} has unknown field ${JSON.stringify(key)}`);
  }
  for (const key of allowed) {
    if (!(key in value)) problems.push(`${owner} is missing field ${JSON.stringify(key)}`);
  }
};

const nonEmptyString = (value: unknown, owner: string, problems: string[]): string | undefined => {
  if (typeof value !== "string" || value.trim().length === 0) {
    problems.push(`${owner} must be a non-empty string`);
    return undefined;
  }
  return value;
};

const identifier = (value: unknown, owner: string, problems: string[]): string | undefined => {
  const name = nonEmptyString(value, owner, problems);
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (name && !/^[$A-Z_a-z][$\w]*$/.test(name)) {
    problems.push(`${owner} must be a TypeScript identifier`);
    return undefined;
  }
  return name;
};

const sourceFilePath = (value: unknown, owner: string, problems: string[]): string | undefined => {
  const sourceFile = nonEmptyString(value, owner, problems);
  if (!sourceFile) return undefined;
  if (path.posix.isAbsolute(sourceFile) || sourceFile.split("/").includes("..")) {
    problems.push(`${owner} must be a repository-relative path without parent traversal`);
    return undefined;
  }
  if (
    sourceFile !== sourceFile.trim() ||
    sourceFile.includes("\\") ||
    path.posix.normalize(sourceFile) !== sourceFile ||
    sourceFile === "."
  ) {
    problems.push(`${owner} must be a canonical POSIX repository-relative path`);
    return undefined;
  }
  return sourceFile;
};

const parseReasonPolicy = (value: unknown, problems: string[]): BoundaryReasonPolicy | undefined => {
  if (!isRecord(value)) {
    problems.push("exemption_reasons must be an object");
    return undefined;
  }
  checkKeys(value, ["minimum_length", "forbidden_terms"], "exemption_reasons", problems);
  const minimumLength = value.minimum_length;
  if (!Number.isInteger(minimumLength) || Number(minimumLength) < 1) {
    problems.push("exemption_reasons.minimum_length must be a positive integer");
  }
  const forbiddenTerms = value.forbidden_terms;
  if (!Array.isArray(forbiddenTerms) || forbiddenTerms.some((term) => typeof term !== "string" || !term.trim())) {
    problems.push("exemption_reasons.forbidden_terms must contain only non-empty strings");
  }
  if (!Number.isInteger(minimumLength) || Number(minimumLength) < 1 || !Array.isArray(forbiddenTerms)) return undefined;
  if (forbiddenTerms.some((term) => typeof term !== "string" || !term.trim())) return undefined;
  return { minimum_length: Number(minimumLength), forbidden_terms: forbiddenTerms as string[] };
};

export const validReason = (reason: string, policy: BoundaryReasonPolicy): boolean => {
  const normalized = reason.trim().toLowerCase();
  return (
    reason.trim().length >= policy.minimum_length &&
    !policy.forbidden_terms.some((term) => normalized.includes(term.toLowerCase()))
  );
};

interface ParsedSelectorBase {
  readonly sourceFile: string;
  readonly reason: string;
}

const parseSelectorBase = (
  value: JsonRecord,
  owner: string,
  reasonPolicy: BoundaryReasonPolicy | undefined,
  problems: string[],
): ParsedSelectorBase | undefined => {
  const sourceFile = sourceFilePath(value.source_file, `${owner}.source_file`, problems);
  const reason = nonEmptyString(value.reason, `${owner}.reason`, problems);
  if (reason && reasonPolicy && !validReason(reason, reasonPolicy)) {
    problems.push(`${owner}.reason is too short or contains a forbidden term`);
  }
  return sourceFile && reason ? { sourceFile, reason } : undefined;
};

const parseFunctionSelector = (
  value: JsonRecord,
  owner: string,
  policy: BoundaryReasonPolicy | undefined,
  problems: string[],
): FunctionParameterBoundarySelector | undefined => {
  checkKeys(value, ["kind", "source_file", "declaration_name", "parameter_name", "reason"], owner, problems);
  const base = parseSelectorBase(value, owner, policy, problems);
  const declarationName = identifier(value.declaration_name, `${owner}.declaration_name`, problems);
  const parameterName = identifier(value.parameter_name, `${owner}.parameter_name`, problems);
  return base && declarationName && parameterName
    ? {
        kind: "function_parameter",
        source_file: base.sourceFile,
        declaration_name: declarationName,
        parameter_name: parameterName,
        reason: base.reason,
      }
    : undefined;
};

const parseObjectSelector = (
  value: JsonRecord,
  owner: string,
  policy: BoundaryReasonPolicy | undefined,
  problems: string[],
): ObjectPropertyBoundarySelector | undefined => {
  checkKeys(value, ["kind", "source_file", "owner_type_name", "property_name", "reason"], owner, problems);
  const base = parseSelectorBase(value, owner, policy, problems);
  const ownerTypeName = identifier(value.owner_type_name, `${owner}.owner_type_name`, problems);
  const propertyName = nonEmptyString(value.property_name, `${owner}.property_name`, problems);
  return base && ownerTypeName && propertyName
    ? {
        kind: "object_property",
        source_file: base.sourceFile,
        owner_type_name: ownerTypeName,
        property_name: propertyName,
        reason: base.reason,
      }
    : undefined;
};

const parseJsxSelector = (
  value: JsonRecord,
  owner: string,
  policy: BoundaryReasonPolicy | undefined,
  problems: string[],
): JsxPropBoundarySelector | undefined => {
  checkKeys(value, ["kind", "source_file", "component_name", "prop_name", "reason"], owner, problems);
  const base = parseSelectorBase(value, owner, policy, problems);
  const componentName = identifier(value.component_name, `${owner}.component_name`, problems);
  const propName = nonEmptyString(value.prop_name, `${owner}.prop_name`, problems);
  return base && componentName && propName
    ? {
        kind: "jsx_prop",
        source_file: base.sourceFile,
        component_name: componentName,
        prop_name: propName,
        reason: base.reason,
      }
    : undefined;
};

const parseSelector = (
  value: unknown,
  index: number,
  policy: BoundaryReasonPolicy | undefined,
  problems: string[],
): RuntimeBoundarySelector | undefined => {
  const owner = `boundaries[${index}]`;
  if (!isRecord(value)) {
    problems.push(`${owner} must be an object`);
    return undefined;
  }
  if (value.kind === "function_parameter") return parseFunctionSelector(value, owner, policy, problems);
  if (value.kind === "object_property") return parseObjectSelector(value, owner, policy, problems);
  if (value.kind === "jsx_prop") return parseJsxSelector(value, owner, policy, problems);
  problems.push(`${owner}.kind must be function_parameter, object_property, or jsx_prop`);
  return undefined;
};

export const validateClosedContractWideningConfig = (value: unknown): ConfigValidationResult => {
  const problems: string[] = [];
  if (!isRecord(value)) return { problems: ["config must be an object"] };
  checkKeys(value, ["schema_version", "diagnostic_codes", "boundaries", "exemption_reasons"], "config", problems);
  if (value.schema_version !== 1) problems.push("schema_version must be 1");
  const codes = value.diagnostic_codes;
  if (!isRecord(codes)) {
    problems.push("diagnostic_codes must be an object");
  } else {
    checkKeys(codes, ["CCW000"], "diagnostic_codes", problems);
    nonEmptyString(codes.CCW000, "diagnostic_codes.CCW000", problems);
  }
  const reasonPolicy = parseReasonPolicy(value.exemption_reasons, problems);
  const boundaryValues = value.boundaries;
  if (!Array.isArray(boundaryValues)) problems.push("boundaries must be an array");
  const selectors = Array.isArray(boundaryValues)
    ? boundaryValues.flatMap((selector, index) => parseSelector(selector, index, reasonPolicy, problems) ?? [])
    : [];
  const identities = selectors.map(boundarySelectorIdentityKey);
  const duplicates = selectors
    .filter((_selector, index) => {
      const identity = identities[index];
      return identity !== undefined && identities.indexOf(identity) !== index;
    })
    .map(formatBoundarySelectorIdentity);
  if (duplicates.length > 0)
    problems.push(`boundaries contains duplicate selectors: ${[...new Set(duplicates)].join(", ")}`);
  if (
    problems.length > 0 ||
    value.schema_version !== 1 ||
    !isRecord(codes) ||
    typeof codes.CCW000 !== "string" ||
    !codes.CCW000.trim() ||
    !reasonPolicy ||
    !Array.isArray(boundaryValues)
  ) {
    return { problems };
  }
  return {
    config: {
      schema_version: 1,
      diagnostic_codes: { CCW000: codes.CCW000 },
      boundaries: selectors,
      exemption_reasons: reasonPolicy,
    },
    problems,
  };
};

export const semanticTypesPolicySeparationProblems = (value: unknown): readonly string[] => {
  if (!isRecord(value)) return ["semantic-types policy must be an object"];
  const problems: string[] = [];
  for (const key of ["closed_contract_widening", "closed_contract_boundaries"]) {
    if (key in value) problems.push(`semantic-types policy must not own ${key}`);
  }
  const codes = value.diagnostic_codes;
  if (isRecord(codes) && Object.keys(codes).some((code) => code.startsWith("CCW"))) {
    problems.push("semantic-types policy must not own CCW diagnostic codes");
  }
  return problems;
};

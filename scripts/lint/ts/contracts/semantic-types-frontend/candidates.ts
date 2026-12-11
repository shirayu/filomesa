import path from "node:path";
import ts from "@typescript/typescript6";

export type NameMatcher = {
  kind: "exact_match" | "partial_match" | "suffix" | "prefix";
  value: string;
  require_longer_than?: number;
};

export type Policy = {
  unregistered_id_matchers: NameMatcher[];
  excluded_name_matchers: NameMatcher[];
  exemption_reasons: { forbidden_terms: string[]; minimum_length: number };
  frontend_exemption_budget?: {
    max_total: number;
    by_reason: Record<string, number>;
  };
  identifiers: Array<{
    generate_frontend_brand: boolean;
    enforcement_scope?: Array<"backend" | "frontend">;
    frontend_enforcement?: "migrated_only" | "always";
    names: string[];
    matchers?: NameMatcher[];
    category: string;
    typescript_type: string;
  }>;
  forbidden_frontend_casts?: Array<{
    from_type: string;
    to_type: string;
    diagnostic_code: string;
    message: string;
  }>;
  forbidden_frontend_comparisons?: Array<{
    from_type: string;
    to_type: string;
    diagnostic_code: string;
    message: string;
  }>;
};

// Mirrors NameMatcher.matches in scripts/packages/semantic_types/models.py. The cross-runtime
// fixture tests in tests/fixtures/semantic_types/name_matcher_cases.json own drift detection.
export const matchesName = (matcher: NameMatcher, name: string): boolean => {
  const requireLongerThan = matcher.require_longer_than ?? 0;
  if (matcher.kind === "exact_match") return name === matcher.value;
  if (matcher.kind === "partial_match") return name.toLowerCase().includes(matcher.value.toLowerCase());
  if (matcher.kind === "suffix") return name.endsWith(matcher.value) && name.length > requireLongerThan;
  return name.startsWith(matcher.value) && name.length > requireLongerThan;
};

const frontendIdentifiers = (policy: Policy): Policy["identifiers"] =>
  policy.identifiers.filter(
    (identifier) =>
      identifier.generate_frontend_brand &&
      (identifier.enforcement_scope ?? ["backend", "frontend"]).includes("frontend"),
  );

export const frontendBrandTypeNames = (policy: Policy): Set<string> =>
  new Set(frontendIdentifiers(policy).map((identifier) => identifier.typescript_type));

const byteSizeIdentifier = (policy: Policy): Policy["identifiers"][number] | undefined =>
  policy.identifiers.find((identifier) => identifier.category === "byte_size");

const LOCAL_IDENTIFIER_TYPES = new Set<string>();

export const validExemptionReason = (reason: string, policy: Policy): boolean => {
  const normalized = reason.trim().toLowerCase();
  return (
    reason.trim().length >= policy.exemption_reasons.minimum_length &&
    !policy.exemption_reasons.forbidden_terms.some((term) => normalized.includes(term.toLowerCase()))
  );
};

export const normalize = (value: string): string => value.replaceAll("\\", "/");

// config/policy/semantic-types.json registers only the backend (snake_case) spelling of each name;
// a frontend identifier written in camelCase is matched by normalizing it to snake_case first.
// Already-snake_case identifiers pass through unchanged, so this is safe to apply unconditionally.
// regex: justified - parses repository source for repository analysis or contract tooling
export const toSnakeCase = (name: string): string => name.replace(/([a-z0-9])([A-Z])/g, "$1_$2").toLowerCase();

export const shouldScan = (file: string, rootDir: string): boolean => {
  const relative = normalize(path.relative(rootDir, file));
  return (
    relative.startsWith("frontend/src/") &&
    !relative.includes("/types/api/") &&
    !relative.includes("/types/setup-api/") &&
    !relative.includes("/types/workflow/") &&
    !relative.includes("/__fixtures__/") &&
    !relative.includes("/__tests__/") &&
    // regex: justified - parses repository source for repository analysis or contract tooling
    !/(?:\.test|\.spec)\.tsx?$/.test(relative) &&
    !relative.endsWith(".d.ts")
  );
};

export const bindingNames = (name: ts.BindingName | ts.PropertyName): ts.Identifier[] => {
  if (ts.isIdentifier(name)) return [name];
  if (!ts.isArrayBindingPattern(name) && !ts.isObjectBindingPattern(name)) return [];
  return name.elements.flatMap((element) => (ts.isOmittedExpression(element) ? [] : bindingNames(element.name)));
};

export const rootExpressionIdentifierName = (node: ts.Expression): string | undefined =>
  ts.isIdentifier(node)
    ? node.text
    : ts.isCallExpression(node) ||
        ts.isPropertyAccessExpression(node) ||
        ts.isAsExpression(node) ||
        ts.isParenthesizedExpression(node)
      ? rootExpressionIdentifierName(node.expression)
      : undefined;

export const semanticTypeName = (type: ts.Type, policy: Policy): string | undefined => {
  const semanticTypes = new Set(frontendIdentifiers(policy).map((identifier) => identifier.typescript_type));
  const alias = type.aliasSymbol?.getName();
  if (alias && semanticTypes.has(alias)) return alias;
  if (type.isUnionOrIntersection()) {
    const names = new Set(
      type.types.map((item) => semanticTypeName(item, policy)).filter((name): name is string => name !== undefined),
    );
    return names.size === 1 ? [...names][0] : undefined;
  }
  const symbol = type.getSymbol()?.getName();
  return symbol && semanticTypes.has(symbol) ? symbol : undefined;
};

export const localIdentifierTypeName = (type: ts.Type): string | undefined => {
  const alias = type.aliasSymbol?.getName();
  if (alias && LOCAL_IDENTIFIER_TYPES.has(alias)) return alias;
  if (type.isUnionOrIntersection()) {
    const names = new Set(
      type.types.map((item) => localIdentifierTypeName(item)).filter((name): name is string => name !== undefined),
    );
    return names.size === 1 ? [...names][0] : undefined;
  }
  const symbol = type.getSymbol()?.getName();
  return symbol && LOCAL_IDENTIFIER_TYPES.has(symbol) ? symbol : undefined;
};

export const expectedType = (name: string, policy: Policy): string | undefined =>
  frontendIdentifiers(policy).find((identifier) => matchesRegisteredIdentifier(identifier, name))?.typescript_type;

export const frontendEnforcementMode = (name: string, policy: Policy): "migrated_only" | "always" | undefined =>
  frontendIdentifiers(policy).find((identifier) => matchesRegisteredIdentifier(identifier, name))
    ?.frontend_enforcement ?? undefined;

const matchesRegisteredIdentifier = (identifier: Policy["identifiers"][number], name: string): boolean =>
  identifier.names.includes(toSnakeCase(name)) ||
  (identifier.frontend_enforcement === "always" &&
    (identifier.matchers ?? []).some(
      (matcher) => matchesName(matcher, name) || matchesName(matcher, toSnakeCase(name)),
    ));

export const matchesExcludedName = (matcher: NameMatcher, name: string): boolean =>
  matchesName(matcher, name) || matchesName(matcher, toSnakeCase(name));

export const isByteSizeName = (name: string, policy: Policy): boolean => {
  const byteSize = byteSizeIdentifier(policy);
  if (!byteSize) return false;
  return (
    byteSize.names.includes(toSnakeCase(name)) ||
    (byteSize.matchers ?? []).some((matcher) => matchesName(matcher, name))
  );
};

export const isCandidateName = (name: string, policy: Policy): boolean =>
  policy.unregistered_id_matchers.some((matcher) => matchesName(matcher, name)) ||
  frontendIdentifiers(policy).some((identifier) => matchesRegisteredIdentifier(identifier, name));

export const classify = (
  name: string,
  policy: Policy,
): "domain" | "transport" | "local" | "external" | "false_positive" => {
  if (frontendIdentifiers(policy).some((identifier) => matchesRegisteredIdentifier(identifier, name))) return "domain";
  if (policy.excluded_name_matchers.some((matcher) => matchesExcludedName(matcher, name))) return "external";
  const lowered = name.toLowerCase();
  if (["event", "step", "run", "interaction", "request"].some((token) => lowered.includes(token))) return "local";
  if (name === "id") return "false_positive";
  return "transport";
};

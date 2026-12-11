import type { TypeScriptCategory, TypeScriptTargetResolution } from "./models";
import { TYPESCRIPT_CATEGORIES, TYPESCRIPT_TARGET_RESOLUTIONS } from "./models";
import { TYPESCRIPT_POLICY_EXPECTATIONS, type TypeScriptPolicyRuleExpectation } from "./typescript_policy_expectations";

export type TypeScriptPolicyDisposition = "allowed" | "forbidden";
export type TypeScriptPolicyDecision = "accept" | "reject";

export type TypeScriptPolicyRule = Readonly<{
  category: TypeScriptCategory;
  ownerItem: string;
  disposition: TypeScriptPolicyDisposition;
  targetResolutions: readonly (TypeScriptTargetResolution | null)[];
  decision: TypeScriptPolicyDecision;
}>;

const ACCEPTED_TARGET_RESOLUTIONS: readonly (TypeScriptTargetResolution | null)[] = [null, "resolved", "intrinsic"];

export const TYPESCRIPT_POLICY: readonly TypeScriptPolicyRule[] = [
  {
    category: "as_const",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: ACCEPTED_TARGET_RESOLUTIONS,
    decision: "accept",
  },
  {
    category: "generated",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: ACCEPTED_TARGET_RESOLUTIONS,
    decision: "accept",
  },
  {
    category: "trusted_brand_boundary",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: ACCEPTED_TARGET_RESOLUTIONS,
    decision: "accept",
  },
  {
    category: "compiler_api",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: ACCEPTED_TARGET_RESOLUTIONS,
    decision: "accept",
  },
  {
    category: "semantic_test_brand",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: ACCEPTED_TARGET_RESOLUTIONS,
    decision: "accept",
  },
  {
    category: "test_mock_bypass",
    ownerItem: "TS-OTHER-TEST",
    disposition: "forbidden",
    targetResolutions: ["resolved", "intrinsic"],
    decision: "reject",
  },
  {
    category: "test_assertion",
    ownerItem: "TS-OTHER-TEST",
    disposition: "forbidden",
    targetResolutions: ["resolved", "intrinsic"],
    decision: "reject",
  },
  {
    category: "external_boundary",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: ACCEPTED_TARGET_RESOLUTIONS,
    decision: "accept",
  },
  {
    category: "production_narrowing",
    ownerItem: "TS-PROD-TOOLING",
    disposition: "forbidden",
    targetResolutions: ["resolved", "intrinsic"],
    decision: "reject",
  },
  {
    category: "production_narrowing",
    ownerItem: "TS-PROD-CHAT-RUNTIME",
    disposition: "forbidden",
    targetResolutions: ["resolved", "intrinsic"],
    decision: "reject",
  },
  {
    category: "unresolved",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: [null, "resolved", "intrinsic", "unresolved"],
    decision: "reject",
  },
];

const rules = new Map<string, readonly TypeScriptPolicyRule[]>();
for (const rule of TYPESCRIPT_POLICY) {
  rules.set(rule.category, [...(rules.get(rule.category) ?? []), rule]);
}

export type TypeScriptPolicyRow = Readonly<{
  id: string;
  category: string;
  owner_item: string;
  disposition: string;
  target_resolution: string | null;
}>;

const isTypeScriptCategory = (value: string): value is TypeScriptCategory =>
  TYPESCRIPT_CATEGORIES.some((category) => category === value);

const isRecord = (value: unknown): value is Readonly<Record<string, unknown>> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const parsePolicyRow = (value: unknown): TypeScriptPolicyRow | undefined => {
  if (!isRecord(value)) return undefined;
  if (typeof value.id !== "string" || value.id.length === 0) return undefined;
  if (typeof value.category !== "string" || value.category.length === 0) return undefined;
  if (typeof value.owner_item !== "string" || value.owner_item.length === 0) return undefined;
  if (value.disposition !== "allowed" && value.disposition !== "forbidden") return undefined;
  if (
    value.target_resolution !== null &&
    (typeof value.target_resolution !== "string" ||
      !TYPESCRIPT_TARGET_RESOLUTIONS.some((resolution) => resolution === value.target_resolution))
  ) {
    return undefined;
  }
  return {
    id: value.id,
    category: value.category,
    owner_item: value.owner_item,
    disposition: value.disposition,
    target_resolution: value.target_resolution,
  };
};

const typeScriptPolicyRuleKey = (rule: TypeScriptPolicyRule): string =>
  JSON.stringify([rule.category, rule.ownerItem, rule.disposition, [...rule.targetResolutions].sort(), rule.decision]);

const typeScriptPolicyRuleExpectationKey = (rule: TypeScriptPolicyRuleExpectation): string =>
  JSON.stringify([rule.category, rule.ownerItem, rule.disposition, [...rule.targetResolutions].sort(), rule.decision]);

export const validateTypeScriptPolicyRules = (
  policy: readonly TypeScriptPolicyRule[] = TYPESCRIPT_POLICY,
): string[] => {
  const issues: string[] = [];
  const ruleKeys = policy.map(typeScriptPolicyRuleKey);
  if (new Set(ruleKeys).size !== ruleKeys.length) issues.push("TypeScript policy contains duplicate rules");
  const policyCategories = new Set(policy.map((rule) => rule.category));
  const extractorCategories = new Set<TypeScriptCategory>(TYPESCRIPT_CATEGORIES);
  const missing = TYPESCRIPT_CATEGORIES.filter((category) => !policyCategories.has(category));
  const unknown = [...policyCategories].filter((category) => !extractorCategories.has(category));
  if (missing.length > 0) issues.push(`TypeScript policy is missing extractor categories: ${missing.join(", ")}`);
  if (unknown.length > 0) issues.push(`TypeScript policy has unknown categories: ${unknown.join(", ")}`);
  const unresolvedRules = policy.filter((rule) => rule.category === "unresolved");
  if (unresolvedRules.length !== 1 || unresolvedRules[0]?.decision !== "reject") {
    issues.push("TypeScript unresolved policy must reject");
  }
  const expectedCategories = new Set(TYPESCRIPT_POLICY_EXPECTATIONS.map((rule) => rule.category));
  const expectedMissing = TYPESCRIPT_CATEGORIES.filter((category) => !expectedCategories.has(category));
  const expectedUnknown = [...expectedCategories].filter((category) => !isTypeScriptCategory(category));
  if (expectedMissing.length > 0) {
    issues.push(`TypeScript policy expectations are missing extractor categories: ${expectedMissing.join(", ")}`);
  }
  if (expectedUnknown.length > 0) {
    issues.push(`TypeScript policy expectations have unknown categories: ${expectedUnknown.join(", ")}`);
  }
  const expectedKeys = TYPESCRIPT_POLICY_EXPECTATIONS.map(typeScriptPolicyRuleExpectationKey).sort();
  if (JSON.stringify([...ruleKeys].sort()) !== JSON.stringify(expectedKeys)) {
    issues.push("TypeScript policy rule tuple mismatch against independent expectations");
  }
  for (const rule of policy) {
    const invalidTargetResolutions = rule.targetResolutions.filter(
      (resolution) => resolution !== null && !TYPESCRIPT_TARGET_RESOLUTIONS.includes(resolution),
    );
    if (invalidTargetResolutions.length > 0) {
      issues.push(`TypeScript policy rule has unknown target resolutions: ${rule.category}`);
    }
  }
  return issues;
};

export const validateTypeScriptPolicy = (rows: readonly unknown[]): string[] => {
  const issues: string[] = [];
  const seen = new Set<string>();
  for (const [index, value] of rows.entries()) {
    const row = parsePolicyRow(value);
    if (!row) {
      issues.push(`malformed TypeScript policy row at index ${index}`);
      continue;
    }
    if (seen.has(row.id)) issues.push(`duplicate TypeScript policy row: ${row.id}`);
    seen.add(row.id);
    const categoryRules = rules.get(row.category);
    if (!categoryRules) {
      issues.push(`unknown TypeScript policy category: ${row.category}`);
      continue;
    }
    const identityRule = categoryRules.find(
      (rule) => row.owner_item === rule.ownerItem && row.disposition === rule.disposition,
    );
    if (!identityRule) {
      issues.push(`TypeScript policy mismatch for ${row.id}: ${row.category}`);
      continue;
    }
    const matchingRule = categoryRules.find(
      (rule) =>
        row.owner_item === rule.ownerItem &&
        row.disposition === rule.disposition &&
        rule.targetResolutions.some((resolution) => resolution === row.target_resolution),
    );
    if (!matchingRule) {
      issues.push(`TypeScript policy row has forbidden target resolution: ${row.id}`);
      continue;
    }
    if (matchingRule.decision === "reject") {
      issues.push(`TypeScript policy rejects ${row.disposition} category for ${row.id}: ${row.category}`);
    }
  }
  issues.push(...validateTypeScriptPolicyRules());
  return issues;
};

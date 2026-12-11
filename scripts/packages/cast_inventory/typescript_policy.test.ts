import { describe, expect, it } from "vitest";
import {
  TYPESCRIPT_POLICY,
  type TypeScriptPolicyRow,
  type TypeScriptPolicyRule,
  validateTypeScriptPolicy,
  validateTypeScriptPolicyRules,
} from "./typescript_policy";
import { TYPESCRIPT_POLICY_EXPECTATIONS } from "./typescript_policy_expectations";

const FORBIDDEN_ROW: TypeScriptPolicyRow = {
  id: "typescript|fixture.ts|fixture|fixture|0",
  category: "production_narrowing",
  owner_item: "TS-PROD-TOOLING",
  disposition: "forbidden",
  target_resolution: "resolved",
};

describe("validateTypeScriptPolicy", () => {
  it("rejects a live forbidden tuple", () => {
    expect(validateTypeScriptPolicy([FORBIDDEN_ROW])).toContainEqual(
      expect.stringContaining("TypeScript policy rejects forbidden category"),
    );
  });

  it.each([
    [{ ...FORBIDDEN_ROW, id: "" }, "malformed TypeScript policy row"],
    [{ ...FORBIDDEN_ROW, category: "new_category" }, "unknown TypeScript policy category"],
    [{ ...FORBIDDEN_ROW, owner_item: "WRONG" }, "TypeScript policy mismatch"],
    [{ ...FORBIDDEN_ROW, disposition: "allowed" }, "TypeScript policy mismatch"],
    [{ ...FORBIDDEN_ROW, target_resolution: "unresolved" }, "forbidden target resolution"],
    [
      {
        ...FORBIDDEN_ROW,
        category: "unresolved",
        owner_item: "CAST-INVENTORY",
        disposition: "allowed",
        target_resolution: "unresolved",
      },
      "TypeScript policy rejects allowed category",
    ],
    [{ category: "production_narrowing" }, "malformed TypeScript policy row"],
  ])("rejects a closed-boundary mutation", (row, expectedIssue) => {
    expect(validateTypeScriptPolicy([row]).join(" ")).toContain(expectedIssue);
  });

  it("rejects duplicate row identities", () => {
    expect(validateTypeScriptPolicy([FORBIDDEN_ROW, FORBIDDEN_ROW])).toContain(
      `duplicate TypeScript policy row: ${FORBIDDEN_ROW.id}`,
    );
  });
});

describe("validateTypeScriptPolicyRules", () => {
  it("rejects missing, duplicate, and accepting-unresolved rule mutations", () => {
    const missingRule = TYPESCRIPT_POLICY.filter((rule) => rule.category !== "as_const");
    const firstRule = TYPESCRIPT_POLICY[0];
    if (!firstRule) throw new Error("TypeScript policy fixture is empty");
    const duplicateRule = [...TYPESCRIPT_POLICY, firstRule];
    const acceptingUnresolved = TYPESCRIPT_POLICY.map(
      (rule): TypeScriptPolicyRule => (rule.category === "unresolved" ? { ...rule, decision: "accept" } : rule),
    );

    expect(validateTypeScriptPolicyRules(missingRule).join(" ")).toContain(
      "TypeScript policy is missing extractor categories: as_const",
    );
    expect(validateTypeScriptPolicyRules(duplicateRule)).toContain("TypeScript policy contains duplicate rules");
    expect(validateTypeScriptPolicyRules(acceptingUnresolved)).toContain("TypeScript unresolved policy must reject");
  });

  const ruleFields = ["category", "ownerItem", "disposition", "targetResolutions", "decision"];
  const ruleMutations = TYPESCRIPT_POLICY_EXPECTATIONS.flatMap((_, index) =>
    ruleFields.map((field) => ({ field, index })),
  );

  it.each(ruleMutations)("rejects the independent $field mutation for rule $index", ({ field, index }) => {
    const mutatedPolicy = TYPESCRIPT_POLICY.map((rule, ruleIndex): TypeScriptPolicyRule => {
      if (ruleIndex !== index) return rule;
      const mutatedRule = { ...rule };
      const value = field === "targetResolutions" ? ["mutated_target"] : `mutated_${field}`;
      Object.defineProperty(mutatedRule, field, { value });
      return mutatedRule;
    });

    expect(validateTypeScriptPolicyRules(mutatedPolicy)).toContain(
      "TypeScript policy rule tuple mismatch against independent expectations",
    );
  });
});

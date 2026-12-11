export type TypeScriptPolicyRuleExpectation = Readonly<{
  category: string;
  ownerItem: string;
  disposition: string;
  targetResolutions: readonly (string | null)[];
  decision: string;
}>;

export const TYPESCRIPT_POLICY_EXPECTATIONS: readonly TypeScriptPolicyRuleExpectation[] = [
  {
    category: "as_const",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: [null, "resolved", "intrinsic"],
    decision: "accept",
  },
  {
    category: "generated",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: [null, "resolved", "intrinsic"],
    decision: "accept",
  },
  {
    category: "trusted_brand_boundary",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: [null, "resolved", "intrinsic"],
    decision: "accept",
  },
  {
    category: "compiler_api",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: [null, "resolved", "intrinsic"],
    decision: "accept",
  },
  {
    category: "semantic_test_brand",
    ownerItem: "CAST-INVENTORY",
    disposition: "allowed",
    targetResolutions: [null, "resolved", "intrinsic"],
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
    targetResolutions: [null, "resolved", "intrinsic"],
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

export const TYPESCRIPT_CATEGORIES = [
  "as_const",
  "generated",
  "trusted_brand_boundary",
  "compiler_api",
  "semantic_test_brand",
  "test_mock_bypass",
  "test_assertion",
  "external_boundary",
  "production_narrowing",
  "unresolved",
] as const;

export type TypeScriptCategory = (typeof TYPESCRIPT_CATEGORIES)[number];

export type InventoryDisposition = "allowed" | "forbidden";

export const TYPESCRIPT_TARGET_RESOLUTIONS = ["resolved", "intrinsic", "unresolved"] as const;

export type TypeScriptTargetResolution = (typeof TYPESCRIPT_TARGET_RESOLUTIONS)[number];

export type TypeScriptSite = {
  readonly category: TypeScriptCategory;
  readonly contextualTarget: string | null;
  readonly disposition: InventoryDisposition;
  readonly enclosingDeclaration: string;
  readonly fingerprint: string;
  readonly id: string;
  readonly ordinal: number;
  readonly ownerItem: string;
  readonly path: string;
  readonly provenance: string;
  readonly reason: string;
  readonly sourceEvidence: string;
  readonly target: string;
  readonly targetResolution: TypeScriptTargetResolution;
};

export type TypeScriptDoubleAssertionSite = Readonly<{
  column: number;
  declarationKind: "variable" | "function" | "class" | "method" | null;
  declarationScope: "module" | "nested" | null;
  enclosingDeclaration: string;
  innerTarget: "unknown";
  line: number;
  path: string;
  symbol: string;
  target: string;
}>;

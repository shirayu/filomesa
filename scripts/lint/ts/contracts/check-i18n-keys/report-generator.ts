import type { TranslationUsage } from "./ast-parser.js";
import { DYNAMIC_I18N_PATTERNS } from "./dynamic-patterns.js";
import type {
  MissingInterpolationIssue,
  TranslationReferenceIssue,
  UnformattedNumberInterpolationIssue,
} from "./key-validator.js";

export interface ValidationResult {
  missingKeys: TranslationUsage[];
  missingInterpolationVariables: MissingInterpolationIssue[];
  unformattedNumberInterpolations?: UnformattedNumberInterpolationIssue[];
  unusedKeys: string[];
  excludedErrorKeys: number;
  totalUsedKeys: number;
  totalDefinedKeys: number;
  removedUnusedKeys: number;
  invalidTranslationReferences: TranslationReferenceIssue[];
  totalTranslationReferences: number;
  totalResolvedTranslationReferences: number;
}

export interface CLIOptions {
  removeUnused: boolean;
  dynamicPatterns: string[];
}

export function generateReport(result: ValidationResult): string {
  const lines: string[] = [];

  lines.push("📋 I18n Key Validation Report");
  lines.push("================================");
  lines.push("");

  const missingI18nKeys = result.missingKeys.filter((usage) => !usage.key.startsWith("__LITERAL__:"));
  const stringLiterals = result.missingKeys.filter((usage) => usage.key.startsWith("__LITERAL__:"));

  addSummarySection(lines, result, missingI18nKeys, stringLiterals);
  addMissingKeysSection(lines, missingI18nKeys);
  addStringLiteralsSection(lines, stringLiterals);
  addInvalidReferencesSection(lines, result.invalidTranslationReferences);
  addMissingInterpolationSection(lines, result.missingInterpolationVariables);
  addUnformattedNumberInterpolationSection(lines, result.unformattedNumberInterpolations ?? []);
  addUnusedKeysSection(lines, result.unusedKeys);
  addErrorKeysInfoSection(lines, result.excludedErrorKeys);
  addValidationResultSection(lines, missingI18nKeys, stringLiterals, result);

  return lines.join("\n");
}

function addSummarySection(
  lines: string[],
  result: ValidationResult,
  missingI18nKeys: TranslationUsage[],
  stringLiterals: TranslationUsage[],
): void {
  lines.push("📊 Summary:");
  lines.push(`   Total used keys: ${result.totalUsedKeys}`);
  lines.push(`   Total defined keys: ${result.totalDefinedKeys}`);
  lines.push(`   Missing keys: ${missingI18nKeys.length}`);
  lines.push(`   Missing interpolation variables: ${result.missingInterpolationVariables.length}`);
  lines.push(`   Unformatted numeric interpolations: ${result.unformattedNumberInterpolations?.length ?? 0}`);
  lines.push(`   Hardcoded strings: ${stringLiterals.length}`);
  lines.push(`   Unused keys: ${result.unusedKeys.length}`);
  if (result.removedUnusedKeys > 0) {
    lines.push(`   Removed unused keys: ${result.removedUnusedKeys}`);
  }
  lines.push(`   Excluded error keys: ${result.excludedErrorKeys}`);
  lines.push(`   Unresolvable $t() references: ${result.invalidTranslationReferences.length}`);
  lines.push(`   Translation $t() references: ${result.totalTranslationReferences}`);
  lines.push(`   Resolved $t() references: ${result.totalResolvedTranslationReferences}`);
  lines.push("");
}

function addMissingKeysSection(lines: string[], missingI18nKeys: TranslationUsage[]): void {
  if (missingI18nKeys.length === 0) {
    return;
  }

  lines.push("❌ Missing Keys:");
  lines.push("----------------");
  for (const usage of missingI18nKeys) {
    lines.push(`   "${usage.key}" in ${usage.file}:${usage.line}:${usage.column}`);
  }
  lines.push("");
}

function addStringLiteralsSection(lines: string[], stringLiterals: TranslationUsage[]): void {
  if (stringLiterals.length === 0) {
    return;
  }

  lines.push("⚠️  Hardcoded String Literals (should use i18n):");
  lines.push("------------------------------------------------");
  for (const usage of stringLiterals) {
    const literal = usage.key.replace("__LITERAL__:", "");
    lines.push(`   "${literal}" in ${usage.file}:${usage.line}:${usage.column}`);
  }
  lines.push("");
}

function addInvalidReferencesSection(lines: string[], invalidReferences: TranslationReferenceIssue[]): void {
  if (invalidReferences.length === 0) {
    return;
  }

  lines.push("❌ Unresolvable $t() References:");
  lines.push("-------------------------------");
  for (const issue of invalidReferences) {
    lines.push(`   "${issue.reference}" referenced from "${issue.key}" (value: "${issue.value}")`);
  }
  lines.push("");
}

function addMissingInterpolationSection(lines: string[], issues: MissingInterpolationIssue[]): void {
  if (issues.length === 0) {
    return;
  }

  lines.push("❌ Missing Interpolation Variables:");
  lines.push("-----------------------------------");
  for (const issue of issues) {
    lines.push(`   "${issue.variable}" for "${issue.key}" in ${issue.file}:${issue.line}:${issue.column}`);
  }
  lines.push("");
}

function addUnformattedNumberInterpolationSection(
  lines: string[],
  issues: UnformattedNumberInterpolationIssue[],
): void {
  if (issues.length === 0) return;

  lines.push("❌ Unformatted Numeric Interpolations:");
  lines.push("-------------------------------------");
  for (const issue of issues) {
    lines.push(`   "${issue.variable}" for "${issue.key}" must use the number interpolation format`);
  }
  lines.push("");
}

function addUnusedKeysSection(lines: string[], unusedKeys: string[]): void {
  if (unusedKeys.length === 0) {
    return;
  }

  lines.push("⚠️  Unused Keys:");
  lines.push("----------------");
  for (const key of unusedKeys) {
    lines.push(`   "${key}"`);
  }
  lines.push("");
}

function addErrorKeysInfoSection(lines: string[], excludedErrorKeys: number): void {
  if (excludedErrorKeys === 0) {
    return;
  }

  lines.push("ℹ️  Error Key Exclusion:");
  lines.push("------------------------");
  lines.push(`   ${excludedErrorKeys} error.** keys were excluded from unused detection`);
  lines.push("   These keys are validated separately by scripts/lint/py/contracts/check_error_codes.py");
  lines.push("");
}

function addValidationResultSection(
  lines: string[],
  missingI18nKeys: TranslationUsage[],
  stringLiterals: TranslationUsage[],
  result: ValidationResult,
): void {
  const hasErrors =
    missingI18nKeys.length > 0 ||
    result.missingInterpolationVariables.length > 0 ||
    (result.unformattedNumberInterpolations?.length ?? 0) > 0 ||
    result.invalidTranslationReferences.length > 0 ||
    stringLiterals.length > 0;

  if (!hasErrors) {
    lines.push("✅ All translation keys are valid!");
    if (result.unusedKeys.length > 0) {
      lines.push("⚠️  Note: Some unused keys were found but validation passed.");
    }
    return;
  }

  lines.push("❌ Validation failed. Please fix the issues above.");
  if (stringLiterals.length > 0) {
    lines.push("💡 Tip: Replace hardcoded strings with t() calls using i18n keys.");
  }
}

export function parseArgs(args: string[]): CLIOptions {
  const dynamicPatterns = new Set<string>(DYNAMIC_I18N_PATTERNS);

  for (let i = 0; i < args.length; i++) {
    if (args[i] === "--dynamic-pattern" && i + 1 < args.length) {
      dynamicPatterns.add(args[i + 1]);
      i++; // Skip the next argument as it's the pattern value
    }
  }

  return {
    removeUnused: args.includes("--remove-unused"),
    dynamicPatterns: [...dynamicPatterns],
  };
}

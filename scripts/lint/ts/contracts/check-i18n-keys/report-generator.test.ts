import { describe, expect, it } from "vitest";
import { DYNAMIC_I18N_PATTERNS } from "./dynamic-patterns.js";
import { generateReport, parseArgs, type ValidationResult } from "./report-generator.js";

const baseResult: ValidationResult = {
  missingKeys: [],
  missingInterpolationVariables: [],
  unusedKeys: [],
  excludedErrorKeys: 0,
  totalUsedKeys: 0,
  totalDefinedKeys: 0,
  removedUnusedKeys: 0,
  invalidTranslationReferences: [],
  totalTranslationReferences: 0,
  totalResolvedTranslationReferences: 0,
};

describe("report-generator parseArgs", () => {
  it("parses remove-unused flag and merges CLI dynamic patterns with the canonical list", () => {
    const options = parseArgs(["--remove-unused", "--dynamic-pattern", "chat.forms."]);

    expect(options.removeUnused).toBe(true);
    expect(options.dynamicPatterns).toEqual([...DYNAMIC_I18N_PATTERNS, "chat.forms."]);
  });

  it("does not duplicate a CLI dynamic pattern already in the canonical list", () => {
    const options = parseArgs(["--dynamic-pattern", "chat.shortcuts."]);

    expect(options.dynamicPatterns).toEqual([...DYNAMIC_I18N_PATTERNS]);
  });

  it("reports removed unused keys when cleanup mode deleted entries", () => {
    const report = generateReport({
      ...baseResult,
      removedUnusedKeys: 2,
    });

    expect(report).toContain("Removed unused keys: 2");
  });
});

describe("report-generator generateReport", () => {
  it("shows success state while warning about unused keys and excluded error keys", () => {
    const report = generateReport({
      ...baseResult,
      unusedKeys: ["chat.oldKey"],
      excludedErrorKeys: 3,
      totalUsedKeys: 5,
      totalDefinedKeys: 6,
    });

    expect(report).toContain("📋 I18n Key Validation Report");
    expect(report).toContain("⚠️  Unused Keys:");
    expect(report).toContain('"chat.oldKey"');
    expect(report).toContain("ℹ️  Error Key Exclusion:");
    expect(report).toContain("✅ All translation keys are valid!");
    expect(report).toContain("⚠️  Note: Some unused keys were found but validation passed.");
  });

  it("lists missing keys, hardcoded strings, and invalid references then flags failure", () => {
    const report = generateReport({
      ...baseResult,
      missingKeys: [
        { key: "chat.missing", file: "Component.tsx", line: 1, column: 5 },
        { key: "__LITERAL__:Submit", file: "Component.tsx", line: 2, column: 3 },
      ],
      invalidTranslationReferences: [{ key: "chat.title", reference: "chat.unknown", value: "$t(chat.unknown)" }],
      totalUsedKeys: 2,
      totalDefinedKeys: 1,
    });

    expect(report).toContain("❌ Missing Keys:");
    expect(report).toContain('"chat.missing" in Component.tsx:1:5');
    expect(report).toContain("⚠️  Hardcoded String Literals (should use i18n):");
    expect(report).toContain('"Submit" in Component.tsx:2:3');
    expect(report).toContain("❌ Unresolvable $t() References:");
    expect(report).toContain('"chat.unknown" referenced from "chat.title" (value: "$t(chat.unknown)")');
    expect(report).toContain("❌ Validation failed. Please fix the issues above.");
    expect(report).toContain("💡 Tip: Replace hardcoded strings with t() calls using i18n keys.");
  });
});

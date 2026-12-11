import fs from "node:fs/promises";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import {
  extractKeysFromContent,
  type PropertyKeyUsage,
  type TranslationExtraction,
  type TranslationUsage,
} from "./check-i18n-keys/ast-parser.js";
import { removeUnusedKeys } from "./check-i18n-keys/json-operations.js";
import {
  addDynamicKeyReferences,
  collectTranslationReferences,
  countKeys,
  extractErrorCodesFromPython,
  extractErrorCodesFromTypeScript,
  findMissingInterpolationVariables,
  findMissingPropertyKeys,
  findUnformattedNumberInterpolations,
  findUnusedKeys,
  keyExists,
  validateDynamicKey,
} from "./check-i18n-keys/key-validator.js";
import {
  type CLIOptions,
  generateReport,
  parseArgs,
  type ValidationResult,
} from "./check-i18n-keys/report-generator.js";

class I18nKeyChecker {
  private readonly frontendSrcPath: string;
  private readonly translationFilePath: string;
  private readonly errorCodesFilePath: string;
  private readonly clientErrorCodesFilePath: string;
  private dynamicPatterns: string[];

  constructor(dynamicPatterns: string[] = []) {
    const rootDir = process.cwd();
    this.frontendSrcPath = path.join(rootDir, "frontend/src");
    this.translationFilePath = path.join(rootDir, "frontend/src/locales/en");
    this.errorCodesFilePath = path.join(rootDir, "filomesa/domain/errors/codes.py");
    this.clientErrorCodesFilePath = path.join(rootDir, "frontend/src/types/errors.ts");
    this.dynamicPatterns = dynamicPatterns;
  }

  async check(options?: CLIOptions): Promise<ValidationResult> {
    const [usedKeyData, definedKeys, backendErrorCodes, clientErrorCodes] = await Promise.all([
      this.extractUsedKeys(),
      this.loadDefinedKeys(),
      extractErrorCodesFromPython(this.errorCodesFilePath),
      extractErrorCodesFromTypeScript(this.clientErrorCodesFilePath),
    ]);
    const errorCodes = new Set([...backendErrorCodes, ...clientErrorCodes]);
    const {
      issues: invalidTranslationReferences,
      referencedKeys,
      totalReferences,
      totalResolvedReferences,
    } = collectTranslationReferences(definedKeys);

    const missingKeys = usedKeyData.usages.filter((usage) => {
      if (usage.isDynamic) {
        return validateDynamicKey(usage.key, definedKeys, usedKeyData.propertyKeyValues);
      }
      return !keyExists(usage.key, definedKeys);
    });
    const missingInterpolationVariables = findMissingInterpolationVariables(usedKeyData.usages, definedKeys);
    const unformattedNumberInterpolations = findUnformattedNumberInterpolations(definedKeys);
    const missingPropertyKeys = findMissingPropertyKeys(usedKeyData.propertyKeyValues, definedKeys);

    // Create used key set and add dynamic key references
    const usedKeySet = new Set(usedKeyData.usages.map((usage) => usage.key));
    addDynamicKeyReferences(
      usedKeyData.usages,
      usedKeySet,
      definedKeys,
      this.dynamicPatterns,
      usedKeyData.propertyKeyValues,
    );
    for (const key of referencedKeys) {
      usedKeySet.add(key);
    }

    const { unusedKeys, excludedErrorKeys } = findUnusedKeys(definedKeys, usedKeySet, errorCodes);
    const removedUnusedKeys = options?.removeUnused ? unusedKeys.length : 0;

    // Remove unused keys if requested
    if (options?.removeUnused && unusedKeys.length > 0) {
      await removeUnusedKeys(unusedKeys, this.translationFilePath);
    }

    return {
      missingKeys: [...missingKeys, ...missingPropertyKeys],
      missingInterpolationVariables,
      unformattedNumberInterpolations,
      unusedKeys: options?.removeUnused ? [] : unusedKeys,
      excludedErrorKeys,
      totalUsedKeys: usedKeySet.size,
      totalDefinedKeys: countKeys(definedKeys),
      removedUnusedKeys,
      invalidTranslationReferences,
      totalTranslationReferences: totalReferences,
      totalResolvedTranslationReferences: totalResolvedReferences,
    };
  }

  private async extractUsedKeys(): Promise<TranslationExtraction> {
    const files = await this.findTsxFiles();
    const usages: TranslationUsage[] = [];
    const propertyKeyValues = new Map<string, PropertyKeyUsage[]>();

    for (const file of files) {
      const content = await fs.readFile(file, "utf-8");
      const fileExtraction = extractKeysFromContent(content, file);

      // regex: justified - parses repository source for repository analysis or contract tooling
      const isTestFile = /\.test\.(?:ts|tsx)$/.test(file) || file.includes("__tests__/");
      if (isTestFile) {
        // Include t() usages from test files (for unused-key detection) but skip hardcoded literals
        usages.push(...fileExtraction.usages.filter((u) => !u.key.startsWith("__LITERAL__:")));
      } else {
        usages.push(...fileExtraction.usages);
        for (const [propertyName, values] of fileExtraction.propertyKeyValues) {
          const existing = propertyKeyValues.get(propertyName) ?? [];
          propertyKeyValues.set(propertyName, [...existing, ...values]);
        }
      }
    }

    return { usages, propertyKeyValues };
  }

  private async findTsxFiles(): Promise<string[]> {
    const files: string[] = [];

    const walk = async (dir: string): Promise<void> => {
      const entries = await fs.readdir(dir, { withFileTypes: true });

      for (const entry of entries) {
        const fullPath = path.join(dir, entry.name);

        if (entry.isDirectory()) {
          await walk(fullPath);
          // regex: justified - parses repository source for repository analysis or contract tooling
        } else if (entry.isFile() && /\.(ts|tsx)$/.test(entry.name) && !entry.name.endsWith(".gen.ts")) {
          files.push(fullPath);
        }
      }
    };

    await walk(this.frontendSrcPath);
    return files;
  }

  private async loadDefinedKeys(): Promise<Record<string, unknown>> {
    try {
      // Import the TypeScript index file which properly merges all translations
      const modulePath = path.resolve(this.translationFilePath, "index.ts");

      // Use dynamic import to load the ES module
      const module = await import(`file://${modulePath}`);
      const keys = module.default;

      return keys;
    } catch (error) {
      console.error(`Failed to load translation files from: ${this.translationFilePath}`);
      console.error("Error:", error);
      throw error;
    }
  }
}

const resultToIssues = (result: ValidationResult): Issue[] => [
  ...result.missingKeys.map((usage) => ({
    file: usage.file,
    line: usage.line,
    column: usage.column,
    message: `Missing or invalid i18n key: ${usage.key}`,
  })),
  ...result.invalidTranslationReferences.map((issue) => ({
    file: "frontend/src/locales/en",
    message: `Unresolvable $t() reference "${issue.reference}" from "${issue.key}" (value: "${issue.value}")`,
  })),
  ...result.missingInterpolationVariables.map((issue) => ({
    file: issue.file,
    line: issue.line,
    column: issue.column,
    message: `Missing i18n interpolation variable "${issue.variable}" for "${issue.key}"`,
  })),
  ...(result.unformattedNumberInterpolations ?? []).map((issue) => ({
    file: "frontend/src/locales/en",
    message: `Numeric i18n interpolation "${issue.variable}" for "${issue.key}" must use {{${issue.variable}, number}}`,
  })),
  ...result.unusedKeys.map((key) => ({
    file: "frontend/src/locales/en",
    message: `Unused i18n key: ${key}`,
  })),
];

export const runCheck = async (
  options: CLIOptions = { removeUnused: false, dynamicPatterns: [] },
): Promise<Issue[]> => {
  const checker = new I18nKeyChecker(options.dynamicPatterns);
  const result = await checker.check(options);
  return resultToIssues(result);
};

if (isCli(import.meta.url)) {
  void runCli(async () => {
    const options = parseArgs(process.argv.slice(2));
    const checker = new I18nKeyChecker(options.dynamicPatterns);
    const result = await checker.check(options);
    console.log(generateReport(result));
    return resultToIssues(result);
  }, "I18n keys are synchronized.");
}

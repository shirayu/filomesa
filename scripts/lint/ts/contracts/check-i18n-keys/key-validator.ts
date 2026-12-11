import fs from "node:fs/promises";
import { DYNAMIC_EXPRESSION_PREFIX, type PropertyKeyUsage, type TranslationUsage } from "./ast-parser.js";
import { getAllKeys, keyExists, markPatternKeysAsUsed } from "./translation-helpers.js";

export type { PropertyKeyUsage, TranslationUsage } from "./ast-parser.js";
export type { UnformattedNumberInterpolationIssue } from "./translation-helpers.js";
export {
  collectTranslationReferences,
  countKeys,
  findMissingInterpolationVariables,
  findUnformattedNumberInterpolations,
  getAllKeys,
  keyExists,
  type MissingInterpolationIssue,
  type TranslationReferenceIssue,
} from "./translation-helpers.js";

export function validateDynamicKey(
  dynamicKey: string,
  translations: Record<string, unknown>,
  propertyKeyValues?: Map<string, PropertyKeyUsage[]>,
): boolean {
  if (dynamicKey.startsWith(DYNAMIC_EXPRESSION_PREFIX)) {
    const expressionText = dynamicKey.slice(DYNAMIC_EXPRESSION_PREFIX.length);
    // regex: justified - parses repository source for repository analysis or contract tooling
    const propertyMatch = expressionText.match(/\.([A-Za-z0-9_]+)$/) ?? expressionText.match(/^([A-Za-z0-9_]+)$/);
    const propertyName = propertyMatch?.[1];
    if (propertyName === "error_code" || propertyName === "clientErrorCode" || propertyName === "placeholder") {
      return false;
    }
    const propertyUsages = propertyName ? propertyKeyValues?.get(propertyName) : undefined;
    if (propertyUsages?.length) {
      return false;
    }
    return true;
  }

  if (dynamicKey.includes("${")) {
    if (dynamicKey.includes("apiKeys.create.form.scopeOptions.${")) {
      const pattern = "apiKeys.create.form.scopeOptions.";
      const allKeys = getAllKeys(translations);
      const hasMatchingKeys = allKeys.some((key) => key.startsWith(pattern));
      return !hasMatchingKeys;
    }

    return false;
  }

  return !keyExists(dynamicKey, translations);
}

export function addDynamicKeyReferences(
  usedKeys: TranslationUsage[],
  usedKeySet: Set<string>,
  translations: Record<string, unknown>,
  dynamicPatterns: string[],
  propertyKeyValues?: Map<string, PropertyKeyUsage[]>,
): void {
  for (const usage of usedKeys) {
    if (usage.isDynamic && usage.key.includes("apiKeys.create.form.scopeOptions.${")) {
      const basePattern = "apiKeys.create.form.scopeOptions.";
      markPatternKeysAsUsed(basePattern, translations, usedKeySet);
    }
  }

  for (const pattern of dynamicPatterns) {
    markPatternKeysAsUsed(pattern, translations, usedKeySet);
  }

  if (propertyKeyValues) {
    for (const usages of propertyKeyValues.values()) {
      for (const usage of usages) {
        usedKeySet.add(usage.key);
      }
    }
  }
}

export function findMissingPropertyKeys(
  propertyKeyValues: Map<string, PropertyKeyUsage[]>,
  translations: Record<string, unknown>,
): TranslationUsage[] {
  const missing: TranslationUsage[] = [];
  const seen = new Set<string>();

  for (const usages of propertyKeyValues.values()) {
    for (const usage of usages) {
      if (keyExists(usage.key, translations)) {
        continue;
      }
      const key = `${usage.file}:${usage.line}:${usage.column}:${usage.key}`;
      if (seen.has(key)) {
        continue;
      }
      seen.add(key);
      missing.push({
        key: usage.key,
        file: usage.file,
        line: usage.line,
        column: usage.column,
      });
    }
  }

  return missing;
}

export function findUnusedKeys(
  translations: Record<string, unknown>,
  usedKeys: Set<string>,
  errorCodes: Set<string>,
): { unusedKeys: string[]; excludedErrorKeys: number } {
  const unusedKeys: string[] = [];
  let excludedErrorKeys = 0;

  const traverse = (obj: Record<string, unknown>, prefix = ""): void => {
    for (const [key, value] of Object.entries(obj)) {
      const fullKey = prefix ? `${prefix}.${key}` : key;

      if (isNestedObject(value)) {
        traverse(value as Record<string, unknown>, fullKey);
        continue;
      }

      if (usedKeys.has(fullKey)) {
        continue;
      }

      if (errorCodes.has(fullKey)) {
        excludedErrorKeys++;
      } else {
        unusedKeys.push(fullKey);
      }
    }
  };

  traverse(translations);
  return { unusedKeys, excludedErrorKeys };
}

function isNestedObject(value: unknown): boolean {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export async function extractErrorCodesFromPython(errorCodesFilePath: string): Promise<Set<string>> {
  try {
    const content = await fs.readFile(errorCodesFilePath, "utf-8");
    const errorCodes = new Set<string>();
    // regex: justified - parses repository source for repository analysis or contract tooling
    const errorCodeRegex = /^\s*[A-Z_]+\s*=\s*"(error\.[^"]+)"/gm;

    for (const match of content.matchAll(errorCodeRegex)) {
      errorCodes.add(match[1]);
    }

    return errorCodes;
  } catch (error) {
    console.warn(`Failed to load error codes from ${errorCodesFilePath}:`, error);
    return new Set<string>();
  }
}

/**
 * Extracts frontend-owned client error codes (e.g. CLIENT_ERROR_CODE in
 * frontend/src/types/errors.ts) so they share the same t(error.code) dynamic
 * lookup and unused-key exclusion treatment as backend-owned ErrorCode.
 */
export async function extractErrorCodesFromTypeScript(errorCodesFilePath: string): Promise<Set<string>> {
  try {
    const content = await fs.readFile(errorCodesFilePath, "utf-8");
    const errorCodes = new Set<string>();
    // regex: justified - parses repository source for repository analysis or contract tooling
    const errorCodeRegex = /^\s*[A-Z0-9_]+\s*:\s*"(error\.[^"]+)"/gm;

    for (const match of content.matchAll(errorCodeRegex)) {
      errorCodes.add(match[1]);
    }

    return errorCodes;
  } catch (error) {
    console.warn(`Failed to load error codes from ${errorCodesFilePath}:`, error);
    return new Set<string>();
  }
}

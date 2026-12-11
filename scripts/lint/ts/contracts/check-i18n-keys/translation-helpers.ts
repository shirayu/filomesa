import type { TranslationUsage } from "./ast-types.js";

export interface TranslationReferenceIssue {
  key: string;
  reference: string;
  value: string;
}

export interface MissingInterpolationIssue {
  key: string;
  variable: string;
  file: string;
  line: number;
  column: number;
}

export function keyExists(key: string, translations: Record<string, unknown>): boolean {
  if (key.startsWith("__LITERAL__:")) {
    return false;
  }

  const parts = key.split(".");
  let current: unknown = translations;

  for (const part of parts) {
    if (typeof current !== "object" || current === null || !(part in current)) {
      return false;
    }
    current = (current as Record<string, unknown>)[part];
  }

  return true;
}

export function getTranslationValue(key: string, translations: Record<string, unknown>): unknown {
  const parts = key.split(".");
  let current: unknown = translations;

  for (const part of parts) {
    if (typeof current !== "object" || current === null || !(part in current)) {
      return undefined;
    }
    current = (current as Record<string, unknown>)[part];
  }

  return current;
}

export function extractInterpolationVariables(value: string): string[] {
  const variables = new Set<string>();
  for (const interpolation of parseInterpolations(value)) variables.add(interpolation.variable);
  return [...variables];
}

interface ParsedInterpolation {
  variable: string;
  format?: string;
}

function isIdentifier(value: string): boolean {
  if (value.length === 0) return false;
  const isLetterOrUnderscore = (character: string): boolean =>
    (character >= "A" && character <= "Z") || (character >= "a" && character <= "z") || character === "_";
  const isIdentifierPart = (character: string): boolean =>
    isLetterOrUnderscore(character) || (character >= "0" && character <= "9");
  if (!isLetterOrUnderscore(value[0])) return false;
  for (const character of value.slice(1)) {
    if (!isIdentifierPart(character)) return false;
  }
  return true;
}

function parseInterpolations(value: string): ParsedInterpolation[] {
  const entries: ParsedInterpolation[] = [];
  let offset = 0;
  while (offset < value.length) {
    const start = value.indexOf("{{", offset);
    if (start < 0) break;
    const end = value.indexOf("}}", start + 2);
    if (end < 0) break;

    let expression = value.slice(start + 2, end).trim();
    if (expression.startsWith("-")) expression = expression.slice(1).trimStart();
    const separator = expression.indexOf(",");
    const variable = (separator < 0 ? expression : expression.slice(0, separator)).trim();
    const format =
      separator < 0
        ? undefined
        : expression
            .slice(separator + 1)
            .trim()
            .split(",", 1)[0];
    if (isIdentifier(variable)) entries.push({ variable, format });
    offset = end + 2;
  }
  return entries;
}

const NUMBER_FORMAT_VARIABLES = new Set([
  "accepted",
  "current",
  "count",
  "input",
  "limit",
  "max",
  "min",
  "missing",
  "orphaned",
  "page",
  "position",
  "rejected",
  "scanned",
  "total",
  "used",
  "warningCount",
  "window",
]);

export interface UnformattedNumberInterpolationIssue {
  key: string;
  variable: string;
}

const isNumberFormatVariable = (variable: string): boolean => {
  const normalized = variable.toLowerCase();
  return NUMBER_FORMAT_VARIABLES.has(variable) || normalized.endsWith("count") || normalized.endsWith("total");
};

function collectUnformattedNumberInterpolations(
  value: unknown,
  prefix: string,
  issues: UnformattedNumberInterpolationIssue[],
): void {
  if (typeof value === "string") {
    for (const interpolation of parseInterpolations(value)) {
      if (isNumberFormatVariable(interpolation.variable) && interpolation.format !== "number") {
        issues.push({ key: prefix, variable: interpolation.variable });
      }
    }
    return;
  }
  if (typeof value !== "object" || value === null || Array.isArray(value)) return;

  for (const [key, child] of Object.entries(value)) {
    collectUnformattedNumberInterpolations(child, prefix ? `${prefix}.${key}` : key, issues);
  }
}

export function findUnformattedNumberInterpolations(
  translations: Record<string, unknown>,
): UnformattedNumberInterpolationIssue[] {
  const issues: UnformattedNumberInterpolationIssue[] = [];
  collectUnformattedNumberInterpolations(translations, "", issues);
  return issues;
}

export function findMissingInterpolationVariables(
  usages: TranslationUsage[],
  translations: Record<string, unknown>,
): MissingInterpolationIssue[] {
  const missing: MissingInterpolationIssue[] = [];

  for (const usage of usages) {
    if (!usage.interpolation?.isStatic) {
      continue;
    }

    const translation = getTranslationValue(usage.key, translations);
    if (typeof translation !== "string") {
      continue;
    }

    const providedKeys = new Set(usage.interpolation.providedKeys);
    for (const variable of extractInterpolationVariables(translation)) {
      if (providedKeys.has(variable)) {
        continue;
      }
      missing.push({
        key: usage.key,
        variable,
        file: usage.file,
        line: usage.line,
        column: usage.column,
      });
    }
  }

  return missing;
}

export function getAllKeys(obj: Record<string, unknown>, prefix = ""): string[] {
  const keys: string[] = [];

  for (const [key, value] of Object.entries(obj)) {
    const fullKey = prefix ? `${prefix}.${key}` : key;

    if (typeof value === "object" && value !== null && !Array.isArray(value)) {
      keys.push(...getAllKeys(value as Record<string, unknown>, fullKey));
    } else {
      keys.push(fullKey);
    }
  }

  return keys;
}

export function markPatternKeysAsUsed(
  pattern: string,
  translations: Record<string, unknown>,
  usedKeySet: Set<string>,
): void {
  const allKeys = getAllKeys(translations);
  for (const key of allKeys) {
    if (key.startsWith(pattern)) {
      usedKeySet.add(key);
    }
  }
}

export function collectTranslationReferences(translations: Record<string, unknown>): {
  issues: TranslationReferenceIssue[];
  referencedKeys: Set<string>;
  totalReferences: number;
  totalResolvedReferences: number;
} {
  const issues: TranslationReferenceIssue[] = [];
  const referencedKeys = new Set<string>();
  let totalReferences = 0;
  let totalResolvedReferences = 0;

  const traverse = (value: unknown, currentKey: string): void => {
    if (typeof value === "string") {
      processStringValue(value, currentKey, translations, issues, referencedKeys);
      const references = extractTranslationReferences(value);
      totalReferences += references.length;
      totalResolvedReferences += references.filter((ref) => keyExists(ref, translations)).length;
      return;
    }

    if (Array.isArray(value)) {
      traverseArray(value, currentKey, traverse);
      return;
    }

    if (typeof value === "object" && value !== null) {
      traverseObject(value as Record<string, unknown>, currentKey, traverse);
    }
  };

  traverse(translations, "");

  return { issues, referencedKeys, totalReferences, totalResolvedReferences };
}

function processStringValue(
  value: string,
  currentKey: string,
  translations: Record<string, unknown>,
  issues: TranslationReferenceIssue[],
  referencedKeys: Set<string>,
): void {
  const references = extractTranslationReferences(value);
  for (const reference of references) {
    if (keyExists(reference, translations)) {
      referencedKeys.add(reference);
    } else {
      issues.push({ key: currentKey, reference, value });
    }
  }
}

function traverseArray(value: unknown[], currentKey: string, traverse: (value: unknown, key: string) => void): void {
  value.forEach((item, index) => {
    const nextKey = `${currentKey}[${index}]`;
    traverse(item, nextKey);
  });
}

function traverseObject(
  value: Record<string, unknown>,
  currentKey: string,
  traverse: (value: unknown, key: string) => void,
): void {
  for (const [childKey, childValue] of Object.entries(value)) {
    const nextKey = currentKey ? `${currentKey}.${childKey}` : childKey;
    traverse(childValue, nextKey);
  }
}

export function countKeys(translations: Record<string, unknown>): number {
  let count = 0;

  const traverse = (obj: Record<string, unknown>): void => {
    for (const value of Object.values(obj)) {
      if (typeof value === "object" && value !== null && !Array.isArray(value)) {
        traverse(value as Record<string, unknown>);
      } else {
        count++;
      }
    }
  };

  traverse(translations);
  return count;
}

function extractTranslationReferences(value: string): string[] {
  const references: string[] = [];
  let searchIndex = 0;

  while (searchIndex < value.length) {
    const startIndex = value.indexOf("$t(", searchIndex);
    if (startIndex === -1) break;

    const contentStart = startIndex + 3;
    const endIndex = value.indexOf(")", contentStart);
    if (endIndex === -1) break;

    let reference = value.slice(contentStart, endIndex).trim();
    if (reference.startsWith("'") || reference.startsWith('"')) {
      reference = reference.slice(1);
    }
    if (reference.endsWith("'") || reference.endsWith('"')) {
      reference = reference.slice(0, -1);
    }

    if (reference) {
      references.push(reference);
    }

    searchIndex = endIndex + 1;
  }

  return references;
}

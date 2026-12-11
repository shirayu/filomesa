import path from "node:path";
import { parse } from "@typescript-eslint/typescript-estree";
import { extractKeysFromContentRegex, traverseAST } from "./ast-traversal.js";
import type { PropertyKeyUsage, TranslationExtraction, TranslationUsage } from "./ast-types.js";

export {
  DYNAMIC_EXPRESSION_PREFIX,
  type InterpolationOptions,
  type PropertyKeyUsage,
  type TranslationExtraction,
  type TranslationUsage,
} from "./ast-types.js";

export function extractKeysFromContent(content: string, filePath: string): TranslationExtraction {
  const usages: TranslationUsage[] = [];
  const propertyKeyValues = new Map<string, PropertyKeyUsage[]>();
  const normalizedFilePath = path.isAbsolute(filePath) ? filePath : path.join(process.cwd(), filePath);

  try {
    const ast = parse(content, {
      loc: true,
      range: true,
      jsx: true,
      errorOnUnknownASTType: false,
      errorOnTypeScriptSyntacticAndSemanticIssues: false,
      filePath: normalizedFilePath,
      tsconfigRootDir: path.join(path.dirname(normalizedFilePath), ".."),
      project: "./tsconfig.json",
    });

    traverseAST(ast, usages, propertyKeyValues, normalizedFilePath, content);
  } catch (error) {
    console.warn(`Failed to parse ${filePath}, falling back to regex:`, error);
    return {
      usages: extractKeysFromContentRegex(content, normalizedFilePath),
      propertyKeyValues,
    };
  }

  return { usages, propertyKeyValues };
}

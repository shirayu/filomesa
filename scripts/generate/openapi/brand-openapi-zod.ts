#!/usr/bin/env -S pnpm exec tsx

import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import { isCli } from "../../lib/lint-runner";
import { loadOpenApiBrandMaps, type OpenApiBrandMaps, schemaPropertyBrand } from "../../lib/openapi-brand-map";

const ZOD_FILE = path.join(process.cwd(), "frontend/src/types/api/zod.gen.ts");
const BRAND_IMPORT_MODULE = "@/types/semantic-types.gen";

type Insertion = { at: number; text: string; brand: string };

type PropertyNamesSchema = { minLength?: number; maxLength?: number; pattern?: string };
type OpenApiDocument = {
  components?: { schemas?: Record<string, { propertyNames?: PropertyNamesSchema }> };
};

const NULL_WRAPPING_METHODS = new Set(["nullable", "nullish"]);

/** Finds where to insert `.transform(...)` within a single validator chain (e.g.
 * `z.int().gte(0).nullish()`): immediately before the first `.nullable()`/`.nullish()`
 * call, so nullable-wrapping applies to the already-branded value instead of requiring
 * the transform callback to accept `T | null`. Refinements like `.gte()`/`.min()` that
 * appear *before* the null-wrapping stay untouched, since `.transform()` returns a
 * `ZodPipe` that most refinement methods aren't defined on. Falls back to the end of
 * the whole chain when there is no null-wrapping call. */
const chainInsertionPoint = (expression: ts.Expression): number => {
  let node = expression;
  let insertionPoint = expression.getEnd();
  while (ts.isCallExpression(node) && ts.isPropertyAccessExpression(node.expression)) {
    if (NULL_WRAPPING_METHODS.has(node.expression.name.text)) {
      insertionPoint = node.expression.expression.getEnd();
    }
    node = node.expression.expression;
  }
  return insertionPoint;
};

/** Finds the `z.array(<element>)` call anywhere in `expression`'s callee chain, if any. */
const arrayElementArgument = (expression: ts.Expression): ts.Expression | undefined => {
  let node = expression;
  while (ts.isCallExpression(node)) {
    const callee = node.expression;
    if (ts.isPropertyAccessExpression(callee) && ts.isIdentifier(callee.expression) && callee.expression.text === "z") {
      return callee.name.text === "array" ? node.arguments[0] : undefined;
    }
    if (!ts.isPropertyAccessExpression(callee)) return undefined;
    node = callee.expression;
  }
  return undefined;
};

/** Returns where to insert `.transform(...)` to brand `expression`'s validated value:
 * inside the array element's chain for `z.array(element)...`, else on `expression`'s
 * own chain. `undefined` if `expression` isn't a recognized zod validator chain. */
const insertionPointFor = (expression: ts.Expression): number | undefined => {
  if (!ts.isCallExpression(expression)) return undefined;
  const elementArgument = arrayElementArgument(expression);
  return elementArgument ? chainInsertionPoint(elementArgument) : chainInsertionPoint(expression);
};

const transformSuffix = (brand: string): string => `.transform((v) => v as ${brand})`;

const collectInsertionsForProperties = (
  properties: ts.NodeArray<ts.ObjectLiteralElementLike>,
  brandFor: (propertyName: string) => string | undefined,
  insertions: Insertion[],
): void => {
  for (const property of properties) {
    if (!ts.isPropertyAssignment(property) || !ts.isIdentifier(property.name)) continue;
    const brand = brandFor(property.name.text);
    if (!brand) continue;
    const at = insertionPointFor(property.initializer);
    if (at !== undefined) insertions.push({ at, text: transformSuffix(brand), brand });
  }
};

/** Zod object constructors the generator emits depending on `additionalProperties`. */
const ZOD_OBJECT_CONSTRUCTORS: ReadonlySet<string> = new Set(["z.object", "z.strictObject", "z.looseObject"]);

/** `export const z<Name> = z.object({ ... })`, unwrapped from the `const` declaration. */
const objectLiteralOf = (statement: ts.Statement): { name: string; object: ts.ObjectLiteralExpression } | undefined => {
  if (!ts.isVariableStatement(statement)) return undefined;
  const declaration = statement.declarationList.declarations[0];
  if (!declaration || !ts.isIdentifier(declaration.name) || !declaration.initializer) return undefined;
  const initializer = declaration.initializer;
  if (
    !ts.isCallExpression(initializer) ||
    !ts.isPropertyAccessExpression(initializer.expression) ||
    !ZOD_OBJECT_CONSTRUCTORS.has(initializer.expression.getText()) ||
    !initializer.arguments[0] ||
    !ts.isObjectLiteralExpression(initializer.arguments[0])
  ) {
    return undefined;
  }
  return { name: declaration.name.text, object: initializer.arguments[0] };
};

const collectInsertions = (sourceFile: ts.SourceFile, brandMaps: OpenApiBrandMaps): Insertion[] => {
  const insertions: Insertion[] = [];
  for (const statement of sourceFile.statements) {
    const declaration = objectLiteralOf(statement);
    if (!declaration) continue;
    const { name, object } = declaration;

    if (name.startsWith("z") && (name.endsWith("Path") || name.endsWith("Query"))) {
      const suffix = name.endsWith("Path") ? "Path" : "Query";
      const operationName = name.slice("z".length, -suffix.length);
      collectInsertionsForProperties(
        object.properties,
        (propertyName) => brandMaps.pathParameters.get(`${operationName}.${propertyName}`),
        insertions,
      );
      continue;
    }

    if (name.startsWith("z")) {
      const schemaName = name.slice("z".length);
      collectInsertionsForProperties(
        object.properties,
        (propertyName) => schemaPropertyBrand(brandMaps, schemaName, propertyName),
        insertions,
      );
    }
  }
  return insertions;
};

const recordKeyValidator = (schema: PropertyNamesSchema): string => {
  const unsupported = Object.keys(schema).filter((key) => !["minLength", "maxLength", "pattern"].includes(key));
  if (unsupported.length > 0) {
    throw new Error(`Unsupported propertyNames constraints: ${unsupported.join(", ")}`);
  }
  let validator = "z.string()";
  if (schema.minLength !== undefined) validator += `.min(${schema.minLength})`;
  if (schema.maxLength !== undefined) validator += `.max(${schema.maxLength})`;
  if (schema.pattern !== undefined) validator += `.regex(new RegExp(${JSON.stringify(schema.pattern)}))`;
  return validator;
};

type TextReplacement = { start: number; end: number; text: string };

const variableDeclarations = (sourceFile: ts.SourceFile): Map<string, ts.VariableDeclaration> => {
  const declarations = new Map<string, ts.VariableDeclaration>();
  for (const statement of sourceFile.statements) {
    if (!ts.isVariableStatement(statement)) continue;
    for (const declaration of statement.declarationList.declarations) {
      if (ts.isIdentifier(declaration.name)) declarations.set(declaration.name.text, declaration);
    }
  }
  return declarations;
};

const recordKeyReplacement = (
  zodName: string,
  keyValidator: string,
  declarations: Map<string, ts.VariableDeclaration>,
  sourceFile: ts.SourceFile,
): TextReplacement | undefined => {
  const initializer = declarations.get(zodName)?.initializer;
  if (!initializer || !ts.isCallExpression(initializer)) return undefined;
  if (!ts.isPropertyAccessExpression(initializer.expression) || initializer.expression.getText() !== "z.record") {
    return undefined;
  }
  const keySchema = initializer.arguments[0];
  if (!keySchema) return undefined;
  return { start: keySchema.getStart(sourceFile), end: keySchema.getEnd(), text: keyValidator };
};

const applyTextReplacements = (text: string, replacements: TextReplacement[]): string => {
  let result = text;
  for (const replacement of replacements.sort((a, b) => b.start - a.start)) {
    result = result.slice(0, replacement.start) + replacement.text + result.slice(replacement.end);
  }
  return result;
};

const applyPropertyNames = (text: string, openApi: OpenApiDocument): string => {
  const sourceFile = ts.createSourceFile(ZOD_FILE, text, ts.ScriptTarget.Latest, true);
  const declarations = variableDeclarations(sourceFile);
  const replacements = Object.entries(openApi.components?.schemas ?? {}).flatMap(([schemaName, schema]) => {
    if (!schema.propertyNames) return [];
    const keyValidator = recordKeyValidator(schema.propertyNames);
    return [`z${schemaName}`, `z${schemaName}Writable`]
      .map((zodName) => recordKeyReplacement(zodName, keyValidator, declarations, sourceFile))
      .filter((replacement): replacement is TextReplacement => replacement !== undefined);
  });
  return applyTextReplacements(text, replacements);
};

const applyInsertions = (text: string, insertions: Insertion[]): { text: string; brands: Set<string> } => {
  const sorted = [...insertions].sort((a, b) => b.at - a.at);
  let result = text;
  const brands = new Set<string>();
  for (const insertion of sorted) {
    result = result.slice(0, insertion.at) + insertion.text + result.slice(insertion.at);
    brands.add(insertion.brand);
  }
  for (const brand of brands) {
    // regex: justified - parses repository source for generated contract tooling
    const brandedNullishDefault = new RegExp(
      `(\\.transform\\(\\(v\\) => v as ${brand}\\)(?:\\.(?:nullable|nullish|optional)\\(\\))*\\.default\\()([^\\n)]+)(\\))`,
      "g",
    );
    result = result.replace(brandedNullishDefault, `$1$2 as ${brand}$3`);
  }
  return { text: result, brands };
};

const withBrandImport = (text: string, brands: Set<string>): string => {
  if (brands.size === 0) return text;
  const importNames = [...brands].sort().join(", ");
  const importStatement = `import type { ${importNames} } from "${BRAND_IMPORT_MODULE}";\n`;
  // regex: justified - parses repository source for generated contract tooling
  const zodImportMatch = text.match(/^import \* as z from ['"]zod['"];\n/m);
  if (zodImportMatch?.index !== undefined) {
    const insertAt = zodImportMatch.index + zodImportMatch[0].length;
    return text.slice(0, insertAt) + importStatement + text.slice(insertAt);
  }
  // regex: justified - parses repository source for generated contract tooling
  const headerCommentMatch = text.match(/^(\/\/[^\n]*\n)+/);
  const insertAt = headerCommentMatch ? headerCommentMatch[0].length : 0;
  return text.slice(0, insertAt) + importStatement + text.slice(insertAt);
};

export const brandZodSource = (
  text: string,
  brandMaps: OpenApiBrandMaps,
  fileName = ZOD_FILE,
  openApi?: OpenApiDocument,
): { text: string; brandedCount: number } => {
  const sourceFile = ts.createSourceFile(fileName, text, ts.ScriptTarget.Latest, true);
  const insertions = collectInsertions(sourceFile, brandMaps);
  const { text: edited, brands } = applyInsertions(text, insertions);
  const branded = withBrandImport(edited, brands);
  return { text: openApi ? applyPropertyNames(branded, openApi) : branded, brandedCount: insertions.length };
};

const main = (): void => {
  const openApiJsonPath = process.argv[2];
  if (!openApiJsonPath) {
    console.error("Usage: brand-openapi-zod.ts <branded-openapi.json>");
    process.exit(1);
  }
  const zodFile = process.argv[3] ?? ZOD_FILE;
  const brandMaps = loadOpenApiBrandMaps(openApiJsonPath);
  const openApi = JSON.parse(fs.readFileSync(openApiJsonPath, "utf8")) as OpenApiDocument;
  const original = fs.readFileSync(zodFile, "utf8");
  const { text: edited, brandedCount } = brandZodSource(original, brandMaps, zodFile, openApi);
  fs.writeFileSync(zodFile, edited);
  console.log(`✅ Branded ${brandedCount} properties in ${path.relative(process.cwd(), zodFile)}`);
};

if (isCli(import.meta.url)) {
  main();
}

#!/usr/bin/env -S pnpm exec tsx

import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import { isCli } from "../../lib/lint-runner";
import { loadOpenApiBrandMaps, type OpenApiBrandMaps, schemaPropertyBrand } from "../../lib/openapi-brand-map";

const TYPES_FILE = path.join(process.cwd(), "frontend/src/types/api/types.gen.ts");
const BRAND_IMPORT_MODULE = "@/types/semantic-types.gen";

type Edit = { start: number; end: number; brand: string };

/** Rewrites a property's type node to `<Brand>`, preserving `| null` / `Array<...>` wrapping. */
const editForPropertyType = (typeNode: ts.TypeNode, brand: string): Edit => {
  if (ts.isTypeReferenceNode(typeNode) && typeNode.typeName.getText() === "Array" && typeNode.typeArguments?.[0]) {
    const element = typeNode.typeArguments[0];
    return { start: element.getStart(), end: element.getEnd(), brand };
  }
  if (ts.isUnionTypeNode(typeNode)) {
    const nonNullMembers = typeNode.types.filter((member) => member.getText() !== "null");
    if (nonNullMembers.length === 1) {
      return editForPropertyType(nonNullMembers[0], brand);
    }
  }
  return { start: typeNode.getStart(), end: typeNode.getEnd(), brand };
};

const collectEditsForProperties = (
  members: ts.NodeArray<ts.TypeElement>,
  brandFor: (propertyName: string) => string | undefined,
  edits: Edit[],
): void => {
  for (const member of members) {
    if (!ts.isPropertySignature(member) || !member.type || !ts.isIdentifier(member.name)) continue;
    const brand = brandFor(member.name.text);
    if (brand) edits.push(editForPropertyType(member.type, brand));
  }
};

const collectEdits = (sourceFile: ts.SourceFile, brandMaps: OpenApiBrandMaps): Edit[] => {
  const edits: Edit[] = [];
  for (const statement of sourceFile.statements) {
    if (!ts.isTypeAliasDeclaration(statement) || !ts.isTypeLiteralNode(statement.type)) continue;
    const declarationName = statement.name.text;

    collectEditsForProperties(
      statement.type.members,
      (propertyName) => schemaPropertyBrand(brandMaps, declarationName, propertyName),
      edits,
    );

    if (!declarationName.endsWith("Data")) continue;
    const operationName = declarationName.slice(0, -"Data".length);
    const pathMember = statement.type.members.find(
      (member) => ts.isPropertySignature(member) && ts.isIdentifier(member.name) && member.name.text === "path",
    );
    if (pathMember && ts.isPropertySignature(pathMember) && pathMember.type && ts.isTypeLiteralNode(pathMember.type)) {
      collectEditsForProperties(
        pathMember.type.members,
        (propertyName) => brandMaps.pathParameters.get(`${operationName}.${propertyName}`),
        edits,
      );
    }
    const queryMember = statement.type.members.find(
      (member) => ts.isPropertySignature(member) && ts.isIdentifier(member.name) && member.name.text === "query",
    );
    if (
      queryMember &&
      ts.isPropertySignature(queryMember) &&
      queryMember.type &&
      ts.isTypeLiteralNode(queryMember.type)
    ) {
      collectEditsForProperties(
        queryMember.type.members,
        (propertyName) => brandMaps.pathParameters.get(`${operationName}.${propertyName}`),
        edits,
      );
    }
  }
  return edits;
};

const applyEdits = (text: string, edits: Edit[]): { text: string; brands: Set<string> } => {
  const sorted = [...edits].sort((a, b) => b.start - a.start);
  let result = text;
  const brands = new Set<string>();
  for (const edit of sorted) {
    result = result.slice(0, edit.start) + edit.brand + result.slice(edit.end);
    brands.add(edit.brand);
  }
  return { text: result, brands };
};

const withBrandImport = (text: string, brands: Set<string>): string => {
  if (brands.size === 0) return text;
  const importNames = [...brands].sort().join(", ");
  const importStatement = `import type { ${importNames} } from "${BRAND_IMPORT_MODULE}";\n\n`;
  // regex: justified - parses repository source for generated contract tooling
  const headerCommentMatch = text.match(/^(\/\/[^\n]*\n)+/);
  const insertAt = headerCommentMatch ? headerCommentMatch[0].length : 0;
  return text.slice(0, insertAt) + importStatement + text.slice(insertAt);
};

export const brandTypesSource = (
  text: string,
  brandMaps: OpenApiBrandMaps,
  fileName = TYPES_FILE,
): { text: string; brandedCount: number } => {
  const sourceFile = ts.createSourceFile(fileName, text, ts.ScriptTarget.Latest, true);
  const edits = collectEdits(sourceFile, brandMaps);
  const { text: edited, brands } = applyEdits(text, edits);
  return { text: withBrandImport(edited, brands), brandedCount: edits.length };
};

const main = (): void => {
  const openApiJsonPath = process.argv[2];
  const typesFile = process.argv[3] ?? TYPES_FILE;
  if (!openApiJsonPath) {
    console.error("Usage: brand-openapi-types.ts <branded-openapi.json> [types.gen.ts]");
    process.exit(1);
  }
  const brandMaps = loadOpenApiBrandMaps(openApiJsonPath);
  const original = fs.readFileSync(typesFile, "utf8");
  const { text: edited, brandedCount } = brandTypesSource(original, brandMaps, typesFile);
  fs.writeFileSync(typesFile, edited);
  console.log(`✅ Branded ${brandedCount} properties in ${path.relative(process.cwd(), typesFile)}`);
};

if (isCli(import.meta.url)) {
  main();
}

import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import { frontendBrandTypeNames, type Policy } from "./candidates";
import { CONVERSION_MODULE, issueAt, normalize } from "./shared";

/**
 * Detects primitive -> brand constructions that bypass the generated parsers:
 * casts to a brand type declared by the generated semantic-types module (SEMTYP011), and
 * trusted<Brand>() calls whose argument is silenced with `as never` (SEMTYP012).
 *
 * Only symbols whose declaration originates in the generated module count (aliased imports
 * are followed to their original export), so locally declared lookalike types are not
 * flagged. Cast syntax nested in parentheses, arrays (`Brand[]` / `Array<Brand>`), and
 * unions/intersections is unwrapped before the provenance check; unresolved imports and
 * parser errors are the TypeScript typecheck's responsibility, not this checker's
 * fail-closed scope. Applies to every shouldScan target, including test-support modules:
 * generated parsers and canonical factories are the only construction path.
 */

const declaredInConversionModule = (checker: ts.TypeChecker, rootDir: string, symbol: ts.Symbol): boolean => {
  const resolved = symbol.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(symbol) : symbol;
  const fileName = resolved.declarations?.[0]?.getSourceFile().fileName;
  return fileName !== undefined && normalize(path.relative(rootDir, fileName)) === CONVERSION_MODULE;
};

const resolvedExportName = (checker: ts.TypeChecker, symbol: ts.Symbol): string => {
  const resolved = symbol.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(symbol) : symbol;
  return resolved.name;
};

const brandFromTypeReference = (
  checker: ts.TypeChecker,
  rootDir: string,
  brandNames: Set<string>,
  typeNode: ts.TypeReferenceNode,
): string | undefined => {
  if (ts.isIdentifier(typeNode.typeName) && typeNode.typeName.text === "Array") {
    const element = typeNode.typeArguments?.[0];
    return element ? brandWithConversionProvenance(checker, rootDir, brandNames, element) : undefined;
  }
  const symbol = checker.getSymbolAtLocation(typeNode.typeName);
  if (!symbol || !declaredInConversionModule(checker, rootDir, symbol)) return undefined;
  const name = resolvedExportName(checker, symbol);
  return brandNames.has(name) ? name : undefined;
};

const brandWithConversionProvenance = (
  checker: ts.TypeChecker,
  rootDir: string,
  brandNames: Set<string>,
  typeNode: ts.TypeNode,
): string | undefined => {
  if (ts.isParenthesizedTypeNode(typeNode)) {
    return brandWithConversionProvenance(checker, rootDir, brandNames, typeNode.type);
  }
  if (ts.isArrayTypeNode(typeNode)) {
    return brandWithConversionProvenance(checker, rootDir, brandNames, typeNode.elementType);
  }
  if (ts.isUnionTypeNode(typeNode) || ts.isIntersectionTypeNode(typeNode)) {
    for (const member of typeNode.types) {
      const brand = brandWithConversionProvenance(checker, rootDir, brandNames, member);
      if (brand) return brand;
    }
    return undefined;
  }
  return ts.isTypeReferenceNode(typeNode) ? brandFromTypeReference(checker, rootDir, brandNames, typeNode) : undefined;
};

export const checkReverseBrandCast = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.Node,
  relative: string,
  rootDir: string,
): Issue[] => {
  if (relative === CONVERSION_MODULE || !ts.isAsExpression(node)) return [];
  const brand = brandWithConversionProvenance(checker, rootDir, frontendBrandTypeNames(policy), node.type);
  if (!brand) return [];
  return [
    issueAt(
      sourceFile,
      node,
      `SEMTYP011: casting to ${node.type.getText(sourceFile)} bypasses the generated parser; construct ${brand} with parse${brand}()`,
    ),
  ];
};

const unwrappedParentheses = (node: ts.Expression): ts.Expression => {
  let current = node;
  while (ts.isParenthesizedExpression(current)) current = current.expression;
  return current;
};

export const checkTrustedConstructorBypass = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  node: ts.Node,
  relative: string,
  rootDir: string,
): Issue[] => {
  if (relative === CONVERSION_MODULE) return [];
  if (!ts.isCallExpression(node) || !ts.isIdentifier(node.expression)) return [];
  const symbol = checker.getSymbolAtLocation(node.expression);
  if (!symbol) return [];
  const exportName = resolvedExportName(checker, symbol);
  if (!exportName.startsWith("trusted")) return [];
  if (!declaredInConversionModule(checker, rootDir, symbol)) return [];
  const argument = node.arguments[0];
  if (!argument) return [];
  const unwrapped = unwrappedParentheses(argument);
  if (!ts.isAsExpression(unwrapped) || unwrapped.type.kind !== ts.SyntaxKind.NeverKeyword) return [];
  const brand = exportName.slice("trusted".length);
  return [
    issueAt(
      sourceFile,
      unwrapped,
      `SEMTYP012: ${exportName}() must not receive an argument cast to never; validate the value with parse${brand}()`,
    ),
  ];
};

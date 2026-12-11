import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../../../lib/lint-runner";
import { issueAtRoot, normalize } from "../shared";

const CHAT_TEST_ROOT = "frontend/src/features/chat/";
// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /(?:\.test\.|\.spec\.|\/__tests__\/)/;
const SEMANTIC_TYPES_PATH = "/frontend/src/types/semantic-types.gen.ts";

const stripAssertions = (node: ts.Expression): ts.Expression => {
  let current = node;
  while (ts.isAsExpression(current) || ts.isTypeAssertionExpression(current)) current = current.expression;
  return current;
};

const isGeneratedSemanticType = (
  checker: ts.TypeChecker,
  type: ts.Type,
  seen: Set<ts.Type | ts.Symbol> = new Set(),
): boolean => {
  if (seen.has(type)) return false;
  seen.add(type);
  if (type.isUnionOrIntersection()) return type.types.some((item) => isGeneratedSemanticType(checker, item, seen));

  const symbols = [type.aliasSymbol, type.getSymbol()].filter((symbol): symbol is ts.Symbol => symbol !== undefined);
  for (const symbol of symbols) {
    if (seen.has(symbol)) continue;
    seen.add(symbol);
    const declarations = symbol.declarations ?? [];
    if (
      declarations.some((declaration) => normalize(declaration.getSourceFile().fileName).endsWith(SEMANTIC_TYPES_PATH))
    ) {
      return true;
    }
    if (symbol.flags & ts.SymbolFlags.Alias) {
      const aliased = checker.getAliasedSymbol(symbol);
      if (
        (aliased.declarations ?? []).some((declaration) =>
          normalize(declaration.getSourceFile().fileName).endsWith(SEMANTIC_TYPES_PATH),
        )
      ) {
        return true;
      }
    }
  }
  return false;
};

const symbolHasGeneratedDeclaration = (checker: ts.TypeChecker, symbol: ts.Symbol): boolean => {
  if (
    (symbol.declarations ?? []).some((declaration) =>
      normalize(declaration.getSourceFile().fileName).endsWith(SEMANTIC_TYPES_PATH),
    )
  ) {
    return true;
  }
  return Boolean(
    symbol.flags & ts.SymbolFlags.Alias &&
      (checker.getAliasedSymbol(symbol).declarations ?? []).some((declaration) =>
        normalize(declaration.getSourceFile().fileName).endsWith(SEMANTIC_TYPES_PATH),
      ),
  );
};

const typeNodeHasGeneratedProvenance = (checker: ts.TypeChecker, node: ts.TypeNode): boolean => {
  if (ts.isUnionTypeNode(node) || ts.isIntersectionTypeNode(node)) {
    return node.types.some((item) => typeNodeHasGeneratedProvenance(checker, item));
  }
  if (ts.isTypeReferenceNode(node)) {
    const symbol = checker.getSymbolAtLocation(node.typeName);
    return symbol !== undefined && symbolHasGeneratedDeclaration(checker, symbol);
  }
  if (ts.isImportTypeNode(node) && node.qualifier) {
    const symbol = checker.getSymbolAtLocation(node.qualifier);
    return symbol !== undefined && symbolHasGeneratedDeclaration(checker, symbol);
  }
  return false;
};

const typeNodeFromDeclaration = (declaration: ts.Declaration): ts.TypeNode | undefined => {
  if (ts.isParameter(declaration) || ts.isPropertySignature(declaration) || ts.isPropertyDeclaration(declaration)) {
    return declaration.type;
  }
  return undefined;
};

const contextualTypeNode = (checker: ts.TypeChecker, node: ts.Node): ts.TypeNode | undefined => {
  let current: ts.Node = node;
  while (
    current.parent &&
    (ts.isAsExpression(current.parent) ||
      ts.isTypeAssertionExpression(current.parent) ||
      ts.isParenthesizedExpression(current.parent))
  ) {
    current = current.parent;
  }

  if (ts.isPropertyAssignment(current)) {
    const objectType = checker.getContextualType(current.parent);
    const propertyName = current.name.getText(current.getSourceFile());
    const property = objectType && checker.getPropertyOfType(objectType, propertyName);
    return property?.declarations?.map(typeNodeFromDeclaration).find((type): type is ts.TypeNode => type !== undefined);
  }

  if (ts.isCallExpression(current.parent)) {
    const outerCall = current.parent;
    const currentExpression = ts.isExpression(current) ? current : undefined;
    const argumentIndex = currentExpression ? outerCall.arguments.indexOf(currentExpression) : -1;
    if (argumentIndex < 0) return undefined;
    const parameter = checker.getResolvedSignature(outerCall)?.parameters[argumentIndex];
    return parameter?.declarations
      ?.map(typeNodeFromDeclaration)
      .find((type): type is ts.TypeNode => type !== undefined);
  }
  return undefined;
};

const hasSemanticTypeShape = (type: ts.Type): boolean =>
  type.isUnionOrIntersection() ||
  (type.flags &
    (ts.TypeFlags.Any |
      ts.TypeFlags.Unknown |
      ts.TypeFlags.Never |
      ts.TypeFlags.StringLike |
      ts.TypeFlags.NumberLike)) ===
    0;

const isGeneratedContextualType = (checker: ts.TypeChecker, type: ts.Type, node: ts.Node): boolean =>
  isGeneratedSemanticType(checker, type) ||
  (hasSemanticTypeShape(type) &&
    Boolean(
      contextualTypeNode(checker, node) && typeNodeHasGeneratedProvenance(checker, contextualTypeNode(checker, node)!),
    ));

const semanticBuilderCall = (node: ts.Expression): ts.CallExpression | undefined => {
  const expression = stripAssertions(node);
  return ts.isCallExpression(expression) &&
    ts.isIdentifier(expression.expression) &&
    expression.expression.text.startsWith("build")
    ? expression
    : undefined;
};

const propertyMismatchAt = (
  checker: ts.TypeChecker,
  sourceFile: ts.SourceFile,
  rootDir: string,
  property: ts.PropertyAssignment,
): Issue | undefined => {
  const call = semanticBuilderCall(property.initializer);
  if (!call) return undefined;
  const expected = checker.getContextualType(property.initializer);
  const actual = checker.getTypeAtLocation(call);
  if (
    !expected ||
    !isGeneratedContextualType(checker, expected, property) ||
    !isGeneratedSemanticType(checker, actual) ||
    checker.isTypeAssignableTo(actual, expected)
  ) {
    return undefined;
  }
  return issueAtRoot(
    rootDir,
    sourceFile,
    property,
    `SEMTYP002: ${property.name.getText(sourceFile)} expects ${checker.typeToString(expected)}, but ${call.expression.getText(
      sourceFile,
    )} returns ${checker.typeToString(actual)}`,
  );
};

const callMismatchAt = (
  checker: ts.TypeChecker,
  sourceFile: ts.SourceFile,
  rootDir: string,
  call: ts.CallExpression,
): Issue | undefined => {
  if (!ts.isIdentifier(call.expression) || !call.expression.text.startsWith("build")) return undefined;
  const expected = checker.getContextualType(call);
  const actual = checker.getTypeAtLocation(call);
  if (
    !expected ||
    !isGeneratedContextualType(checker, expected, call) ||
    !isGeneratedSemanticType(checker, actual) ||
    checker.isTypeAssignableTo(actual, expected)
  ) {
    return undefined;
  }
  return issueAtRoot(
    rootDir,
    sourceFile,
    call,
    `SEMTYP002: ${call.expression.text} returns ${checker.typeToString(actual)}, but the surrounding boundary expects ${checker.typeToString(expected)}`,
  );
};

const mismatchForNode = (
  checker: ts.TypeChecker,
  sourceFile: ts.SourceFile,
  rootDir: string,
  node: ts.Node,
): Issue | undefined => {
  if (ts.isPropertyAssignment(node)) return propertyMismatchAt(checker, sourceFile, rootDir, node);
  if (ts.isCallExpression(node)) return callMismatchAt(checker, sourceFile, rootDir, node);
  return undefined;
};

export const checkSemanticBuilderFieldCompatibility = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  rootDir: string,
): Issue[] => {
  const mismatches: Issue[] = [];
  const visit = (node: ts.Node): void => {
    const mismatch = mismatchForNode(checker, sourceFile, rootDir, node);
    if (mismatch) mismatches.push(mismatch);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return mismatches;
};

export const isChatSemanticBuilderTestSource = (file: string, rootDir: string): boolean => {
  const relative = normalize(path.relative(rootDir, file));
  return relative.startsWith(CHAT_TEST_ROOT) && TEST_FILE_PATTERN.test(relative);
};

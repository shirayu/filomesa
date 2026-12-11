import path from "node:path";
import ts from "@typescript/typescript6";
import type { TypeScriptDoubleAssertionSite } from "./models";
import { createTypeScriptProgramScan, normalize, TYPESCRIPT_ROOTS, type TypeScriptProgramScan } from "./typescript";

export type TypeScriptDoubleAssertionRuntimeSite = TypeScriptDoubleAssertionSite &
  Readonly<{
    declarationIdentity: ts.Declaration | undefined;
    symbolIdentity: ts.Symbol | undefined;
  }>;

const unwrapParenthesizedExpression = (node: ts.Expression): ts.Expression =>
  ts.isParenthesizedExpression(node) ? unwrapParenthesizedExpression(node.expression) : node;

const declarationNameForNode = (node: ts.Node, sourceFile: ts.SourceFile): string | undefined => {
  if (
    (ts.isFunctionDeclaration(node) ||
      ts.isFunctionExpression(node) ||
      ts.isClassDeclaration(node) ||
      ts.isMethodDeclaration(node)) &&
    node.name !== undefined
  ) {
    return node.name.getText(sourceFile);
  }
  if (ts.isVariableDeclaration(node) && node.name) return node.name.getText(sourceFile);
  return undefined;
};

type DeclarationContext = "source-file" | "module-variable" | "nested";
type DeclarationKind = "variable" | "function" | "class" | "method";

const declarationKindForNode = (node: ts.Node): DeclarationKind | undefined => {
  if (ts.isFunctionDeclaration(node) || (ts.isFunctionExpression(node) && node.name !== undefined)) return "function";
  if (ts.isClassDeclaration(node)) return "class";
  if (ts.isVariableDeclaration(node)) return "variable";
  if (ts.isMethodDeclaration(node)) return "method";
  return undefined;
};

const declarationScopeForNode = (node: ts.Node, context: DeclarationContext): "module" | "nested" | undefined => {
  if (
    ts.isFunctionDeclaration(node) ||
    (ts.isFunctionExpression(node) && node.name !== undefined) ||
    ts.isClassDeclaration(node)
  ) {
    return context === "source-file" ? "module" : "nested";
  }
  if (ts.isVariableDeclaration(node)) {
    return context === "module-variable" ? "module" : "nested";
  }
  if (ts.isMethodDeclaration(node)) return "nested";
  return undefined;
};

const unwrapTypeNode = (node: ts.TypeNode): ts.TypeNode =>
  ts.isParenthesizedTypeNode(node) ? unwrapTypeNode(node.type) : node;

type DeclarationState = Readonly<{
  context: DeclarationContext;
  declaration: ts.Declaration | undefined;
  kind: DeclarationKind | null;
  name: string;
  scope: "module" | "nested" | null;
  symbolIdentity: ts.Symbol | undefined;
}>;

const declarationForNode = (node: ts.Node): ts.Declaration | undefined => {
  if (
    (ts.isFunctionDeclaration(node) ||
      (ts.isFunctionExpression(node) && node.name !== undefined) ||
      ts.isClassDeclaration(node) ||
      ts.isMethodDeclaration(node) ||
      ts.isVariableDeclaration(node)) &&
    node.name !== undefined
  ) {
    return node;
  }
  return undefined;
};

const symbolForDeclaration = (
  declaration: ts.Declaration | undefined,
  checker: ts.TypeChecker,
): ts.Symbol | undefined => {
  const named = declaration as (ts.Declaration & { readonly name?: ts.DeclarationName }) | undefined;
  if (!named?.name || !ts.isIdentifier(named.name)) return undefined;
  return checker.getSymbolAtLocation(named.name);
};

const declarationStateForNode = (
  node: ts.Node,
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  enclosing: string,
  scope: "module" | "nested" | null,
  kind: DeclarationKind | null,
  context: DeclarationContext,
  enclosingDeclaration: ts.Declaration | undefined,
  enclosingSymbol: ts.Symbol | undefined,
): DeclarationState => {
  const declaration = declarationForNode(node);
  return {
    context,
    declaration: declaration ?? enclosingDeclaration,
    kind: declarationKindForNode(node) ?? kind,
    name: declarationNameForNode(node, sourceFile) ?? enclosing,
    scope: declarationScopeForNode(node, context) ?? scope,
    symbolIdentity: symbolForDeclaration(declaration, checker) ?? enclosingSymbol,
  };
};

const childDeclarationContextForNode = (node: ts.Node, context: DeclarationContext): DeclarationContext => {
  if (ts.isSourceFile(node)) return "source-file";
  if (context === "source-file" && ts.isVariableStatement(node)) return "module-variable";
  if (context === "module-variable" && ts.isVariableDeclarationList(node)) return "module-variable";
  return "nested";
};

const doubleAssertionTargetForNode = (node: ts.Node, sourceFile: ts.SourceFile): string | undefined => {
  if (!ts.isAsExpression(node)) return undefined;
  const inner = unwrapParenthesizedExpression(node.expression);
  return ts.isAsExpression(inner) && unwrapTypeNode(inner.type).kind === ts.SyntaxKind.UnknownKeyword
    ? // regex: justified - parses repository source for repository analysis or contract tooling
      node.type.getText(sourceFile).replace(/\s+/g, " ").trim()
    : undefined;
};

export type TypeScriptDoubleAssertionScan = Readonly<{
  checker: ts.TypeChecker;
  program: ts.Program;
  sites: readonly TypeScriptDoubleAssertionRuntimeSite[];
}>;

/**
 * Finds only `as unknown as Target` assertions. Angle-bracket assertions are intentionally
 * outside this contract: they are ambiguous with JSX and the live rule is explicitly named
 * for the `as unknown as` notation.
 */
export const scanTypeScriptDoubleAssertions = (
  root: string,
  roots: readonly string[] = TYPESCRIPT_ROOTS,
  programScan: TypeScriptProgramScan | undefined = undefined,
): TypeScriptDoubleAssertionScan => {
  const scan = programScan ?? createTypeScriptProgramScan(root, roots);
  const { checker, fileNames, program } = scan;
  const sites: TypeScriptDoubleAssertionRuntimeSite[] = [];

  for (const sourceFile of program.getSourceFiles()) {
    const absolute = path.resolve(sourceFile.fileName);
    if (!fileNames.some((file) => path.resolve(file) === absolute)) continue;
    const relativePath = normalize(path.relative(scan.root, absolute));
    const visit = (
      node: ts.Node,
      enclosing = "<module>",
      declarationScope: "module" | "nested" | null = null,
      declarationKind: DeclarationKind | null = null,
      declarationContext: DeclarationContext = "source-file",
      enclosingDeclaration: ts.Declaration | undefined = undefined,
      enclosingSymbol: ts.Symbol | undefined = undefined,
    ): void => {
      const state = declarationStateForNode(
        node,
        sourceFile,
        checker,
        enclosing,
        declarationScope,
        declarationKind,
        declarationContext,
        enclosingDeclaration,
        enclosingSymbol,
      );
      const target = doubleAssertionTargetForNode(node, sourceFile);
      if (target) {
        const position = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
        sites.push({
          column: position.character + 1,
          declarationIdentity: state.declaration,
          declarationKind: state.kind,
          declarationScope: state.scope,
          enclosingDeclaration: state.name,
          innerTarget: "unknown",
          line: position.line + 1,
          path: relativePath,
          symbol: state.name,
          symbolIdentity: state.symbolIdentity,
          target,
        });
      }
      const childContext = childDeclarationContextForNode(node, state.context);
      ts.forEachChild(node, (child) =>
        visit(child, state.name, state.scope, state.kind, childContext, state.declaration, state.symbolIdentity),
      );
    };
    visit(sourceFile);
  }
  return {
    checker,
    program,
    sites: sites.sort((left, right) =>
      `${left.path}:${left.line}:${left.column}`.localeCompare(`${right.path}:${right.line}:${right.column}`),
    ),
  };
};

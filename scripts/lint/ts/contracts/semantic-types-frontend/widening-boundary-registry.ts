import path from "node:path";
import ts from "@typescript/typescript6";
import type { BoundaryRegistry, ResolvedBoundarySelector } from "./widening-boundary";
import type { ClosedContractWideningConfig, RuntimeBoundarySelector } from "./widening-boundary-config";
import { formatBoundarySelectorIdentity } from "./widening-boundary-identity";

export type BoundaryRegistryResolution =
  | { readonly kind: "valid"; readonly registry: BoundaryRegistry }
  | { readonly kind: "invalid"; readonly problems: readonly string[] };

const declarationName = (declaration: ts.Declaration): string | undefined => {
  const named = declaration as ts.Declaration & { readonly name?: ts.DeclarationName };
  return named.name && ts.isIdentifier(named.name) ? named.name.text : undefined;
};

const topLevelDeclarations = (sourceFile: ts.SourceFile): ts.Declaration[] => {
  const declarations: ts.Declaration[] = [];
  for (const statement of sourceFile.statements) {
    if (ts.isVariableStatement(statement)) {
      declarations.push(...statement.declarationList.declarations);
    } else if (ts.isDeclarationStatement(statement)) {
      declarations.push(statement);
    }
  }
  return declarations;
};

const functionLikeForDeclaration = (declaration: ts.Declaration): ts.SignatureDeclaration | undefined => {
  if (ts.isFunctionDeclaration(declaration)) return declaration;
  if (
    ts.isVariableDeclaration(declaration) &&
    declaration.initializer &&
    (ts.isArrowFunction(declaration.initializer) || ts.isFunctionExpression(declaration.initializer))
  ) {
    return declaration.initializer;
  }
  return undefined;
};

const propertyName = (member: ts.TypeElement | ts.ClassElement): string | undefined => {
  if (!member.name) return undefined;
  return ts.isIdentifier(member.name) || ts.isStringLiteral(member.name) || ts.isNumericLiteral(member.name)
    ? member.name.text
    : undefined;
};

const propertyDeclarations = (sourceFile: ts.SourceFile, ownerTypeName: string, name: string): ts.Declaration[] =>
  topLevelDeclarations(sourceFile).flatMap((declaration) => {
    if (declarationName(declaration) !== ownerTypeName) return [];
    const members = ts.isInterfaceDeclaration(declaration)
      ? declaration.members
      : ts.isClassDeclaration(declaration)
        ? declaration.members
        : ts.isTypeAliasDeclaration(declaration) && ts.isTypeLiteralNode(declaration.type)
          ? declaration.type.members
          : [];
    return members
      .filter(
        (member) =>
          (ts.isPropertySignature(member) || ts.isPropertyDeclaration(member)) && propertyName(member) === name,
      )
      .map((member) => member as ts.Declaration);
  });

const sourceFileForSelector = (
  selector: RuntimeBoundarySelector,
  program: ts.Program,
  rootDir: string,
): ts.SourceFile | undefined => {
  const expected = path.resolve(rootDir, selector.source_file).replaceAll("\\", "/");
  return program.getSourceFiles().find((sourceFile) => sourceFile.fileName.replaceAll("\\", "/") === expected);
};

const symbolDeclaration = (symbol: ts.Symbol | undefined): ts.Declaration | undefined =>
  symbol?.valueDeclaration ?? symbol?.declarations?.[0];

const resolveSelector = (
  selector: RuntimeBoundarySelector,
  program: ts.Program,
  rootDir: string,
): readonly ResolvedBoundarySelector[] => {
  const sourceFile = sourceFileForSelector(selector, program, rootDir);
  if (!sourceFile) return [];
  const declarations = topLevelDeclarations(sourceFile);
  if (selector.kind === "function_parameter") {
    return declarations.flatMap((declaration) => {
      if (declarationName(declaration) !== selector.declaration_name) return [];
      const functionLike = functionLikeForDeclaration(declaration);
      if (!functionLike) return [];
      return functionLike.parameters
        .filter((parameter) => ts.isIdentifier(parameter.name) && parameter.name.text === selector.parameter_name)
        .map((parameter) => ({ kind: "function_parameter" as const, parameterDeclaration: parameter }));
    });
  }
  if (selector.kind === "object_property") {
    return propertyDeclarations(sourceFile, selector.owner_type_name, selector.property_name).map(
      (propertyDeclaration) => ({ kind: "object_property" as const, propertyDeclaration }),
    );
  }
  const checker = program.getTypeChecker();
  return declarations.flatMap((declaration) => {
    if (declarationName(declaration) !== selector.component_name) return [];
    const name = (declaration as ts.Declaration & { readonly name?: ts.DeclarationName }).name;
    if (!name) return [];
    const componentDeclaration = symbolDeclaration(checker.getSymbolAtLocation(name));
    const functionLike = functionLikeForDeclaration(declaration);
    const propsParameter = functionLike?.parameters[0];
    const propDeclaration = propsParameter
      ? symbolDeclaration(checker.getTypeAtLocation(propsParameter).getProperty(selector.prop_name))
      : undefined;
    return componentDeclaration && propDeclaration
      ? [{ kind: "jsx_prop" as const, componentDeclaration, propDeclaration }]
      : [];
  });
};

const sameResolvedCapability = (left: ResolvedBoundarySelector, right: ResolvedBoundarySelector): boolean => {
  if (left.kind === "function_parameter" && right.kind === "function_parameter") {
    return left.parameterDeclaration === right.parameterDeclaration;
  }
  if (left.kind === "object_property" && right.kind === "object_property") {
    return left.propertyDeclaration === right.propertyDeclaration;
  }
  if (left.kind === "jsx_prop" && right.kind === "jsx_prop") {
    return left.componentDeclaration === right.componentDeclaration && left.propDeclaration === right.propDeclaration;
  }
  return false;
};

export const resolveBoundaryRegistry = (
  config: ClosedContractWideningConfig,
  program: ts.Program,
  rootDir: string,
): BoundaryRegistryResolution => {
  const selectors: ResolvedBoundarySelector[] = [];
  const problems: string[] = [];
  for (const selector of config.boundaries) {
    const resolved = resolveSelector(selector, program, rootDir);
    if (resolved.length === 0) {
      problems.push(`stale boundary selector: ${formatBoundarySelectorIdentity(selector)}`);
    } else if (resolved.length > 1) {
      problems.push(
        `ambiguous boundary selector: ${formatBoundarySelectorIdentity(selector)} resolved ${resolved.length} declarations`,
      );
    } else {
      const capability = resolved[0]!;
      if (selectors.some((existing) => sameResolvedCapability(existing, capability))) {
        problems.push(`duplicate resolved boundary capability: ${formatBoundarySelectorIdentity(selector)}`);
      } else {
        selectors.push(capability);
      }
    }
  }
  return problems.length > 0 ? { kind: "invalid", problems } : { kind: "valid", registry: { selectors } };
};

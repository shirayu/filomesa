import ts from "@typescript/typescript6";
import type { TrustedTargetOrigin } from "./widening";

export interface TrustedTargetProof {
  readonly origin: TrustedTargetOrigin;
}

const trustedProof = (origin: TrustedTargetOrigin): TrustedTargetProof => ({ origin });

const declarationForSymbol = (symbol: ts.Symbol | undefined): ts.Declaration | undefined =>
  symbol?.valueDeclaration ?? symbol?.declarations?.[0];

const symbolAtLocation = (node: ts.Node, checker: ts.TypeChecker): ts.Symbol | undefined => {
  const symbol = checker.getSymbolAtLocation(node);
  return symbol && (symbol.flags & ts.SymbolFlags.Alias) !== 0 ? checker.getAliasedSymbol(symbol) : symbol;
};

const symbolDeclarationForTypeReference = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
): ts.Declaration | undefined => declarationForSymbol(symbolAtLocation(node.typeName, checker));

const isStringPrimitiveNode = (node: ts.TypeNode): boolean => node.kind === ts.SyntaxKind.StringKeyword;

const isStringLiteralTypeNode = (node: ts.TypeNode): boolean =>
  ts.isLiteralTypeNode(node) && ts.isStringLiteral(node.literal);

const isTrustedLiteralUnion = (node: ts.UnionTypeNode): boolean =>
  node.types.every((part) => isStringPrimitiveNode(part) || isStringLiteralTypeNode(part));

export const trustedProofForNode = (
  node: ts.TypeNode,
  checker: ts.TypeChecker,
  origin: TrustedTargetOrigin,
  seenAliases: Set<ts.TypeAliasDeclaration>,
): TrustedTargetProof | undefined => {
  if (ts.isParenthesizedTypeNode(node)) return trustedProofForNode(node.type, checker, origin, seenAliases);
  if (isStringPrimitiveNode(node)) return trustedProof(origin);
  if (ts.isUnionTypeNode(node) && isTrustedLiteralUnion(node)) return trustedProof(origin);
  if (origin === "non_generic_alias" && ts.isTypeLiteralNode(node)) return trustedProof(origin);
  if (!ts.isTypeReferenceNode(node)) return undefined;

  const declaration = symbolDeclarationForTypeReference(node, checker);
  if (!declaration) return undefined;
  if (!ts.isTypeAliasDeclaration(declaration) || declaration.typeParameters?.length || seenAliases.has(declaration)) {
    return undefined;
  }
  return trustedProofForNode(declaration.type, checker, "non_generic_alias", new Set([...seenAliases, declaration]));
};

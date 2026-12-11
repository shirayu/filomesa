import type ts from "@typescript/typescript6";
import { declarationForResolvedSymbol } from "./widening-symbols";

export const symbolDeclarationForTypeReference = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
): ts.Declaration | undefined => {
  const symbol = checker.getSymbolAtLocation(node.typeName);
  return declarationForResolvedSymbol(symbol, checker);
};

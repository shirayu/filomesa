import ts from "@typescript/typescript6";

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

const unvisitedAliasDeclarationForTypeReference = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
  seenAliases: Set<ts.TypeAliasDeclaration>,
): ts.TypeAliasDeclaration | undefined => {
  const declaration = symbolDeclarationForTypeReference(node, checker);
  return declaration && ts.isTypeAliasDeclaration(declaration) && !seenAliases.has(declaration)
    ? declaration
    : undefined;
};

export const hasConditionalAliasGraphInNode = (
  node: ts.Node | undefined,
  checker: ts.TypeChecker,
  seenAliases = new Set<ts.TypeAliasDeclaration>(),
): boolean => {
  if (!node) return false;
  let found = false;
  const visit = (current: ts.Node): void => {
    if (found) return;
    if (ts.isTypeReferenceNode(current)) {
      const declaration = unvisitedAliasDeclarationForTypeReference(current, checker, seenAliases);
      if (declaration) {
        if (ts.isConditionalTypeNode(declaration.type)) {
          found = true;
          return;
        }
        if (hasConditionalAliasGraphInNode(declaration.type, checker, new Set([...seenAliases, declaration]))) {
          found = true;
          return;
        }
      }
    }
    ts.forEachChild(current, visit);
  };
  visit(node);
  return found;
};

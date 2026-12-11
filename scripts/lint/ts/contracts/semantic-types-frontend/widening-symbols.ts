import ts from "@typescript/typescript6";

/**
 * Classifier/Extractor-neutral helper: given an already-resolved `ts.Symbol`, unwraps aliases
 * (`import { X } from ...`) and returns the underlying declaration. Owned outside both the
 * Classifier and Extractor modules so either side can depend on it without creating a
 * Classifier <-> Extractor dependency.
 */
export const declarationForResolvedSymbol = (
  symbol: ts.Symbol | undefined,
  checker: ts.TypeChecker,
): ts.Declaration | undefined => {
  const target = symbol && (symbol.flags & ts.SymbolFlags.Alias) !== 0 ? checker.getAliasedSymbol(symbol) : symbol;
  return target?.valueDeclaration ?? target?.declarations?.[0];
};

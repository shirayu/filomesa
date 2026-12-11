import ts from "@typescript/typescript6";
import type { CallParameterSlotEvidence } from "./widening";

const declarationForSymbol = (symbol: ts.Symbol | undefined): ts.Declaration | undefined =>
  symbol?.valueDeclaration ?? symbol?.declarations?.[0];

const isParameterDeclaration = (declaration: ts.Declaration | undefined): declaration is ts.ParameterDeclaration =>
  !!declaration && ts.isParameter(declaration);

const parameterSymbolForArgument = (
  signature: ts.Signature | undefined,
  argumentIndex: number,
): ts.Symbol | undefined => {
  const directParameter = signature?.parameters[argumentIndex];
  if (directParameter) return directParameter;
  const lastParameter = signature?.parameters.at(-1);
  const lastDeclaration = declarationForSymbol(lastParameter);
  return isParameterDeclaration(lastDeclaration) && lastDeclaration.dotDotDotToken ? lastParameter : undefined;
};

const parameterSymbolFromSignature = (
  signature: ts.Signature,
  argumentIndex: number,
  expression: ts.Expression,
  checker: ts.TypeChecker,
): ts.Symbol | undefined => {
  const parameterSymbol = parameterSymbolForArgument(signature, argumentIndex);
  if (!parameterSymbol) return undefined;
  const targetType = checker.getTypeOfSymbolAtLocation(parameterSymbol, expression);
  const expressionType = checker.getTypeAtLocation(ts.isSpreadElement(expression) ? expression.expression : expression);
  return checker.isTypeAssignableTo(expressionType, targetType) ? parameterSymbol : undefined;
};

export const parameterSlotForCall = (
  callExpression: ts.CallExpression,
  argumentIndex: number,
  expression: ts.Expression,
  checker: ts.TypeChecker,
): CallParameterSlotEvidence => {
  const candidates: ts.Signature[] = [];
  const signature = checker.getResolvedSignature(callExpression, candidates);
  const candidateMatches =
    candidates.length > 1
      ? candidates.flatMap(
          (candidate) => parameterSymbolFromSignature(candidate, argumentIndex, expression, checker) ?? [],
        )
      : [];
  const parameterSymbol =
    candidateMatches.length === 1 ? candidateMatches[0] : parameterSymbolForArgument(signature, argumentIndex);
  const parameterDeclaration = declarationForSymbol(parameterSymbol);

  if (candidates.length > 1 && candidateMatches.length !== 1) {
    return { kind: "unavailable_parameter_slot", reason: "ambiguous_overload" };
  }

  if (isParameterDeclaration(parameterDeclaration)) {
    if (parameterDeclaration.dotDotDotToken) {
      return {
        kind: "unavailable_parameter_slot",
        reason: "rest_parameter",
        parameterDeclaration,
        parameterTypeNode: parameterDeclaration.type,
      };
    }
    return {
      kind: "exact_parameter_slot",
      parameterDeclaration,
      parameterName: parameterSymbol?.getName(),
      parameterTypeNode: parameterDeclaration.type,
    };
  }

  if (!parameterSymbol && argumentIndex >= (signature?.parameters.length ?? 0)) {
    return { kind: "no_parameter_slot", reason: "arity_mismatch" };
  }

  return { kind: "unavailable_parameter_slot", reason: "unresolved" };
};

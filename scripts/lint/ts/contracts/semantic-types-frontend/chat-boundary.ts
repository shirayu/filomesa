import ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import { type Policy, semanticTypeName } from "./candidates";
import { issueAt } from "./shared";

/**
 * Chat boundary relation checks (SEMTYP009/SEMTYP010): policy-driven forbidden casts and
 * comparisons between semantic types that must stay distinct (e.g. ChatBoundaryKey vs
 * SessionId). Kept separate from the identifier/assertion checks so each responsibility
 * stays reviewable on its own.
 */

const typeIncludesName = (
  checker: ts.TypeChecker,
  type: ts.Type,
  name: string,
  seen: Set<ts.Type> = new Set(),
): boolean => {
  if (seen.has(type)) return false;
  seen.add(type);
  if (checker.typeToString(type).includes(name)) return true;
  if (type.aliasSymbol?.name === name || type.symbol?.name === name) return true;
  if (type.isUnionOrIntersection()) return type.types.some((item) => typeIncludesName(checker, item, name, seen));
  return checker.getTypeArguments(type as ts.TypeReference).some((item) => typeIncludesName(checker, item, name, seen));
};

const isSemanticType = (checker: ts.TypeChecker, type: ts.Type, policy: Policy, name: string): boolean =>
  semanticTypeName(type, policy) === name || typeIncludesName(checker, type, name);

const expressionContainsSemanticType = (
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.Expression,
  name: string,
): boolean => expressionContainsType(checker, node, (type) => isSemanticType(checker, type, policy, name));

const expressionContainsType = (
  checker: ts.TypeChecker,
  node: ts.Expression,
  predicate: (type: ts.Type) => boolean,
): boolean => {
  if (predicate(checker.getTypeAtLocation(node))) return true;
  if (ts.isAsExpression(node) || ts.isParenthesizedExpression(node)) {
    return expressionContainsType(checker, node.expression, predicate);
  }
  return false;
};

const checkChatBoundarySemanticCast = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.AsExpression,
): Issue[] => {
  const sourceType = checker.getTypeAtLocation(node.expression);
  const targetType = checker.getTypeFromTypeNode(node.type);
  return (policy.forbidden_frontend_casts ?? [])
    .filter((relation) => {
      const sourceMatchesFrom =
        isSemanticType(checker, sourceType, policy, relation.from_type) ||
        expressionContainsSemanticType(checker, policy, node.expression, relation.from_type);
      const targetMatchesTo = isSemanticType(checker, targetType, policy, relation.to_type);
      const sourceMatchesTo =
        isSemanticType(checker, sourceType, policy, relation.to_type) ||
        expressionContainsSemanticType(checker, policy, node.expression, relation.to_type);
      const targetMatchesFrom = isSemanticType(checker, targetType, policy, relation.from_type);
      return (sourceMatchesFrom && targetMatchesTo) || (sourceMatchesTo && targetMatchesFrom);
    })
    .map((relation) => issueAt(sourceFile, node, `${relation.diagnostic_code}: ${relation.message}`));
};

const isStrictEqualityExpression = (node: ts.BinaryExpression): boolean =>
  node.operatorToken.kind === ts.SyntaxKind.EqualsEqualsEqualsToken ||
  node.operatorToken.kind === ts.SyntaxKind.ExclamationEqualsEqualsToken;

const checkChatBoundarySemanticComparison = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.BinaryExpression,
): Issue[] => {
  if (!isStrictEqualityExpression(node)) return [];
  const leftType = checker.getTypeAtLocation(node.left);
  const rightType = checker.getTypeAtLocation(node.right);
  return (policy.forbidden_frontend_comparisons ?? [])
    .filter((relation) => {
      const leftMatchesFrom = isSemanticType(checker, leftType, policy, relation.from_type);
      const rightMatchesTo = isSemanticType(checker, rightType, policy, relation.to_type);
      const leftMatchesTo = isSemanticType(checker, leftType, policy, relation.to_type);
      const rightMatchesFrom = isSemanticType(checker, rightType, policy, relation.from_type);
      return (leftMatchesFrom && rightMatchesTo) || (leftMatchesTo && rightMatchesFrom);
    })
    .map((relation) => issueAt(sourceFile, node.operatorToken, `${relation.diagnostic_code}: ${relation.message}`));
};

export const checkChatBoundarySemanticBypass = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.Node,
): Issue[] => {
  if (ts.isAsExpression(node)) return checkChatBoundarySemanticCast(sourceFile, checker, policy, node);
  if (ts.isBinaryExpression(node)) return checkChatBoundarySemanticComparison(sourceFile, checker, policy, node);
  return [];
};

import ts from "@typescript/typescript6";
import type {
  ExpressionWideningAnalysisResult,
  ExpressionWideningCandidate,
  ExpressionWideningScanContext,
} from "./widening";

export interface ClosedContractSourceIdentity {
  readonly kind: "closed_contract";
  readonly name: string;
  readonly typeSymbol: ts.Symbol;
  readonly runtimeSymbol?: ts.Symbol;
}

export interface SemanticBrandSourceIdentity {
  readonly kind: "semantic_brand";
  readonly name: string;
  readonly typeSymbol: ts.Symbol;
}

export interface ContractSourceRegistry {
  readonly closedContracts: readonly ClosedContractSourceIdentity[];
  readonly semanticBrands: readonly SemanticBrandSourceIdentity[];
}

export type ContractSourceFact = ClosedContractSourceIdentity | SemanticBrandSourceIdentity;

export interface PrimitiveTargetFact {
  readonly category: "primitive";
  readonly kind: "string" | "raw_literal_union" | "primitive_object_property";
  readonly type: ts.Type;
}

export type WideningFactsResult =
  | {
      readonly kind: "facts";
      readonly source: ContractSourceFact;
      readonly target: PrimitiveTargetFact;
    }
  | {
      readonly kind: "no_facts";
      readonly reason:
        | "no_candidate"
        | "incomplete_candidate"
        | "source_not_contract"
        | "already_contains_source"
        | "target_not_primitive";
    };

export interface WideningFactsContext extends ExpressionWideningScanContext {
  readonly registry: ContractSourceRegistry;
}

const TARGET_SOURCES = new Set([
  "variable_initializer",
  "assignment_rhs",
  "return_statement",
  "arrow_expression_body",
  "call_argument",
  "spread_to_rest_argument",
  "object_property",
  "jsx_prop",
  "callback_return",
]);

const canonicalSymbol = (checker: ts.TypeChecker, symbol: ts.Symbol | undefined): ts.Symbol | undefined =>
  symbol && symbol.flags & ts.SymbolFlags.Alias ? checker.getAliasedSymbol(symbol) : symbol;

const sameSymbol = (checker: ts.TypeChecker, left: ts.Symbol | undefined, right: ts.Symbol): boolean =>
  canonicalSymbol(checker, left) === canonicalSymbol(checker, right);

const normalizedFileName = (fileName: string): string => fileName.replaceAll("\\", "/");

const isClosedContractModule = (sourceFile: ts.SourceFile): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\/types\/(api|workflow)\/contracts\.gen\.ts$/.test(normalizedFileName(sourceFile.fileName));

const isSemanticBrandModule = (sourceFile: ts.SourceFile): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\/types\/semantic-types\.gen\.ts$/.test(normalizedFileName(sourceFile.fileName));

const exportedSymbol = (checker: ts.TypeChecker, sourceFile: ts.SourceFile, name: string): ts.Symbol | undefined =>
  (sourceFile as ts.SourceFile & { readonly symbol?: ts.Symbol }).symbol
    ? checker
        .getExportsOfModule((sourceFile as ts.SourceFile & { readonly symbol: ts.Symbol }).symbol)
        .find((symbol) => symbol.getName() === name)
    : undefined;

const stringLiteralMembers = (type: ts.Type): readonly ts.Type[] | undefined => {
  const members = type.isUnion() ? type.types : [type];
  return members.length > 0 && members.every((member) => Boolean(member.flags & ts.TypeFlags.StringLiteral))
    ? members
    : undefined;
};

const unwrapTypeNode = (node: ts.TypeNode): ts.TypeNode =>
  ts.isParenthesizedTypeNode(node) ? unwrapTypeNode(node.type) : node;

const runtimeNameFromContractAlias = (declaration: ts.TypeAliasDeclaration): string | undefined => {
  const typeNode = unwrapTypeNode(declaration.type);
  if (ts.isTypeQueryNode(typeNode) && ts.isIdentifier(typeNode.exprName)) return typeNode.exprName.text;
  if (!ts.isIndexedAccessTypeNode(typeNode)) return undefined;
  const objectType = unwrapTypeNode(typeNode.objectType);
  if (!ts.isTypeQueryNode(objectType) || !ts.isIdentifier(objectType.exprName)) return undefined;
  const indexType = unwrapTypeNode(typeNode.indexType);
  if (!ts.isTypeOperatorNode(indexType) || indexType.operator !== ts.SyntaxKind.KeyOfKeyword) return undefined;
  const keyedType = unwrapTypeNode(indexType.type);
  if (!ts.isTypeQueryNode(keyedType) || !ts.isIdentifier(keyedType.exprName)) return undefined;
  return keyedType.exprName.text === objectType.exprName.text ? objectType.exprName.text : undefined;
};

const semanticBrandSyntax = (node: ts.TypeNode): boolean => {
  if (ts.isTypeReferenceNode(node) && ts.isIdentifier(node.typeName) && node.typeName.text === "SemanticIdentifier") {
    return true;
  }
  if (ts.isIntersectionTypeNode(node)) {
    const hasPrimitive = node.types.some(
      (member) => member.kind === ts.SyntaxKind.StringKeyword || member.kind === ts.SyntaxKind.NumberKeyword,
    );
    const hasComputedBrand = node.types.some(
      (member) =>
        ts.isTypeLiteralNode(member) &&
        member.members.some(
          (item) => ts.isPropertySignature(item) && Boolean(item.name && ts.isComputedPropertyName(item.name)),
        ),
    );
    return hasPrimitive && hasComputedBrand;
  }
  return ts.isParenthesizedTypeNode(node) ? semanticBrandSyntax(node.type) : false;
};

const closedContractsForSourceFile = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
): ClosedContractSourceIdentity[] => {
  if (!isClosedContractModule(sourceFile)) return [];
  return sourceFile.statements.flatMap((statement) => {
    if (!ts.isTypeAliasDeclaration(statement)) return [];
    const typeSymbol = exportedSymbol(checker, sourceFile, statement.name.text);
    const runtimeName = runtimeNameFromContractAlias(statement);
    const runtimeSymbol = runtimeName ? exportedSymbol(checker, sourceFile, runtimeName) : undefined;
    const type = checker.getTypeFromTypeNode(statement.type);
    if (!typeSymbol || !stringLiteralMembers(type) || (runtimeName && !runtimeSymbol)) return [];
    return [
      {
        kind: "closed_contract",
        name: statement.name.text,
        typeSymbol,
        ...(runtimeSymbol ? { runtimeSymbol } : {}),
      },
    ];
  });
};

const semanticBrandsForSourceFile = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
): SemanticBrandSourceIdentity[] => {
  if (!isSemanticBrandModule(sourceFile)) return [];
  return sourceFile.statements.flatMap((statement) => {
    if (!ts.isTypeAliasDeclaration(statement) || !semanticBrandSyntax(statement.type)) return [];
    const typeSymbol = exportedSymbol(checker, sourceFile, statement.name.text);
    return typeSymbol ? [{ kind: "semantic_brand", name: statement.name.text, typeSymbol }] : [];
  });
};

export const contractSourceRegistryForProgram = (
  program: ts.Program,
  checker: ts.TypeChecker,
  sourceFiles: readonly ts.SourceFile[] = program.getSourceFiles(),
): ContractSourceRegistry => {
  const validated = validatedSourceFiles(program, sourceFiles);
  return {
    closedContracts: validated.flatMap((sourceFile) => closedContractsForSourceFile(sourceFile, checker)),
    semanticBrands: validated.flatMap((sourceFile) => semanticBrandsForSourceFile(sourceFile, checker)),
  };
};

const validatedSourceFiles = (program: ts.Program, sourceFiles: readonly ts.SourceFile[]): readonly ts.SourceFile[] => {
  const identities = new Set<ts.SourceFile>();
  const normalizedPaths = new Set<string>();
  for (const sourceFile of sourceFiles) {
    if (program.getSourceFile(sourceFile.fileName) !== sourceFile) {
      throw new Error(`contract source file does not belong to the supplied Program: ${sourceFile.fileName}`);
    }
    if (identities.has(sourceFile)) {
      throw new Error(`duplicate contract source file identity: ${sourceFile.fileName}`);
    }
    identities.add(sourceFile);
    const normalizedPath = normalizedFileName(sourceFile.fileName);
    if (normalizedPaths.has(normalizedPath)) {
      throw new Error(`duplicate normalized contract source file path: ${normalizedPath}`);
    }
    normalizedPaths.add(normalizedPath);
  }
  return sourceFiles;
};

const typeContainsSymbol = (
  checker: ts.TypeChecker,
  type: ts.Type,
  symbol: ts.Symbol,
  seen: Set<ts.Type> = new Set(),
): boolean => {
  if (seen.has(type)) return false;
  seen.add(type);
  if (sameSymbol(checker, type.aliasSymbol, symbol) || sameSymbol(checker, type.getSymbol(), symbol)) return true;
  if (type.isUnionOrIntersection() && type.types.some((member) => typeContainsSymbol(checker, member, symbol, seen))) {
    return true;
  }
  return checker
    .getTypeArguments(type as ts.TypeReference)
    .some((argument) => typeContainsSymbol(checker, argument, symbol, seen));
};

const unwrappedExpression = (expression: ts.Expression): ts.Expression => {
  if (
    ts.isParenthesizedExpression(expression) ||
    ts.isAsExpression(expression) ||
    ts.isTypeAssertionExpression(expression)
  ) {
    return unwrappedExpression(expression.expression);
  }
  return expression;
};

const runtimeClosedContract = (
  expression: ts.Expression,
  context: WideningFactsContext,
): ClosedContractSourceIdentity | undefined => {
  const unwrapped = unwrappedExpression(expression);
  const runtimeOwner =
    ts.isPropertyAccessExpression(unwrapped) || ts.isElementAccessExpression(unwrapped)
      ? unwrapped.expression
      : ts.isIdentifier(unwrapped)
        ? unwrapped
        : undefined;
  if (!runtimeOwner) return undefined;
  const runtimeSymbol = context.checker.getSymbolAtLocation(runtimeOwner);
  return context.registry.closedContracts.find(
    (contract) => contract.runtimeSymbol && sameSymbol(context.checker, runtimeSymbol, contract.runtimeSymbol),
  );
};

const sourceTypeForCandidate = (candidate: ExpressionWideningCandidate, checker: ts.TypeChecker): ts.Type => {
  const expression = ts.isSpreadElement(candidate.expression) ? candidate.expression.expression : candidate.expression;
  const sourceType = checker.getTypeAtLocation(expression);
  if (checker.isArrayType(sourceType) || checker.isTupleType(sourceType)) {
    return checker.getTypeArguments(sourceType as ts.TypeReference)[0] ?? sourceType;
  }
  return sourceType;
};

const contractSourceForCandidate = (
  candidate: ExpressionWideningCandidate,
  context: WideningFactsContext,
): ContractSourceFact | undefined => {
  const runtimeContract = runtimeClosedContract(candidate.expression, context);
  if (runtimeContract) return runtimeContract;
  const sourceType = sourceTypeForCandidate(candidate, context.checker);
  return [...context.registry.closedContracts, ...context.registry.semanticBrands].find((source) =>
    typeContainsSymbol(context.checker, sourceType, source.typeSymbol),
  );
};

const targetContainsSource = (
  candidate: ExpressionWideningCandidate,
  source: ContractSourceFact,
  checker: ts.TypeChecker,
): boolean => {
  if (typeContainsSymbol(checker, candidate.target.type, source.typeSymbol)) return true;
  return Boolean(
    candidate.target.typeNode &&
      typeContainsSymbol(checker, checker.getTypeFromTypeNode(candidate.target.typeNode), source.typeSymbol),
  );
};

const isNullish = (type: ts.Type): boolean =>
  Boolean(type.flags & (ts.TypeFlags.Null | ts.TypeFlags.Undefined | ts.TypeFlags.Void));

const primitiveStringType = (type: ts.Type): boolean =>
  Boolean(type.flags & (ts.TypeFlags.String | ts.TypeFlags.StringLiteral));

const normalizedTargetType = (candidate: ExpressionWideningCandidate, checker: ts.TypeChecker): ts.Type => {
  const targetType = candidate.target.type;
  if (
    candidate.target.source === "spread_to_rest_argument" &&
    (checker.isArrayType(targetType) || checker.isTupleType(targetType))
  ) {
    return checker.getTypeArguments(targetType as ts.TypeReference)[0] ?? targetType;
  }
  return targetType;
};

const primitiveTargetForCandidate = (
  candidate: ExpressionWideningCandidate,
  checker: ts.TypeChecker,
): PrimitiveTargetFact | undefined => {
  const targetType = normalizedTargetType(candidate, checker);
  const members = targetType.isUnion() ? targetType.types.filter((member) => !isNullish(member)) : [targetType];
  if (members.length === 0 || !members.every(primitiveStringType)) return undefined;
  const kind =
    candidate.target.source === "object_property"
      ? "primitive_object_property"
      : members.some((member) => Boolean(member.flags & ts.TypeFlags.StringLiteral))
        ? "raw_literal_union"
        : "string";
  return { category: "primitive", kind, type: targetType };
};

const isRecord = (value: unknown): value is Readonly<Record<string, unknown>> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isExpressionNode = (value: unknown): value is ts.Expression =>
  isRecord(value) && typeof value.kind === "number" && typeof value.getText === "function";

const isBoundaryMetadataResult = (value: unknown): boolean =>
  value === undefined || (isRecord(value) && (value.kind === "exact" || value.kind === "unavailable"));

const completeCandidate = (candidate: unknown): candidate is ExpressionWideningCandidate => {
  if (!isRecord(candidate) || !isRecord(candidate.target)) return false;
  const expression = candidate.expression;
  const target = candidate.target;
  const boundaryMetadata = candidate.boundaryMetadata;
  if (
    !isExpressionNode(expression) ||
    !target.type ||
    typeof target.type !== "object" ||
    !("flags" in target.type) ||
    typeof target.type.flags !== "number" ||
    !isBoundaryMetadataResult(boundaryMetadata) ||
    ((!isRecord(boundaryMetadata) || boundaryMetadata.kind !== "unavailable") && !target.typeNode) ||
    typeof target.source !== "string" ||
    !TARGET_SOURCES.has(target.source) ||
    (candidate.origin !== "direct" && candidate.origin !== "non_generic_alias") ||
    typeof candidate.label !== "string"
  ) {
    return false;
  }
  try {
    return candidate.label === expression.getText();
  } catch {
    return false;
  }
};

export const wideningFactsForCandidate = (candidate: unknown, context: WideningFactsContext): WideningFactsResult => {
  if (!candidate) return { kind: "no_facts", reason: "no_candidate" };
  if (!completeCandidate(candidate)) return { kind: "no_facts", reason: "incomplete_candidate" };
  const source = contractSourceForCandidate(candidate, context);
  if (!source) return { kind: "no_facts", reason: "source_not_contract" };
  if (targetContainsSource(candidate, source, context.checker)) {
    return { kind: "no_facts", reason: "already_contains_source" };
  }
  const target = primitiveTargetForCandidate(candidate, context.checker);
  return target ? { kind: "facts", source, target } : { kind: "no_facts", reason: "target_not_primitive" };
};

export const wideningFactsForExpressionAnalysis = (
  analysis: ExpressionWideningAnalysisResult,
  context: WideningFactsContext,
): WideningFactsResult =>
  wideningFactsForCandidate(analysis.kind === "candidate" ? analysis.candidate : undefined, context);

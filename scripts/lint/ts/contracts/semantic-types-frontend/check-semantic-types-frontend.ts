import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import { isCli, runCli } from "../../../../lib/lint-runner";
import {
  bindingNames,
  classify,
  expectedType,
  frontendEnforcementMode,
  isByteSizeName,
  isCandidateName,
  localIdentifierTypeName,
  type Policy,
  rootExpressionIdentifierName,
  semanticTypeName,
  shouldScan,
  validExemptionReason,
} from "./candidates";
import { checkChatBoundarySemanticBypass } from "./chat-boundary";
import { createFrontendAnalysisProgram } from "./frontend-program-factory";
import { checkFrontendExemptionBudget, collectFrontendExemptionInventoryFromProgram } from "./inventory";
import { loadSemanticTypesPolicy } from "./policy-guard";
import { checkReverseBrandCast, checkTrustedConstructorBypass } from "./reverse-cast";
import {
  checkSemanticBuilderFieldCompatibility,
  isChatSemanticBuilderTestSource,
} from "./semantic-builder-field/checker";
import {
  CONVERSION_MODULE,
  exemptionDirectives,
  exemptionFor,
  issueAt,
  issueAtPosition,
  normalize,
  POLICY_PATH,
} from "./shared";
import { type CcwDecisionContext, ccwContextForProgram, checkCcwUsage } from "./widening-checker";

export {
  checkFrontendExemptionBudget,
  collectFrontendExemptionInventory,
  type FrontendExemptionInventoryItem,
  summarizeFrontendExemptions,
} from "./inventory";

// The only file allowed to convert a byte count into KiB/MiB/GiB via raw arithmetic:
// it defines formatBytes(), the sanctioned ByteSize -> human-readable formatter.
const BYTE_SIZE_FORMATTER_FILE = "frontend/src/utils/formatBytes.ts";
const BYTE_SIZE_CONVERSION_FACTORS = new Set([1000, 1024]);
const SESSION_ID_CONVERTERS = new Set(["parseSessionId", "trustedSessionId"]);
// regex: justified - parses repository source for repository analysis or contract tooling
const UUID_PATTERN = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
const MIGRATED_DOMAIN_PREFIXES = [
  "frontend/src/features/chat/execution-history/",
  "frontend/src/hooks/api/useApiKeys.ts",
];
const MIGRATED_DOMAIN_FILES = new Set([
  "frontend/src/features/chat/automation/executor.llm.ts",
  "frontend/src/features/chat/automation/guards.ts",
  "frontend/src/features/chat/automation/streamRuntime.ts",
  "frontend/src/features/chat/messages/components/MessageAttachmentSections.tsx",
  "frontend/src/features/chat/messages/components/MessageBody.helpers.tsx",
  "frontend/src/features/chat/sessions/useTempSessionPersistence.ts",
  "frontend/src/hooks/useTempChatSaveAction.tsx",
]);

const isMigratedDomainFile = (relative: string): boolean =>
  MIGRATED_DOMAIN_FILES.has(relative) || MIGRATED_DOMAIN_PREFIXES.some((prefix) => relative.startsWith(prefix));

const enclosingFunctionName = (node: ts.Node): string | undefined => {
  let current: ts.Node | undefined = node;
  while (current) {
    if (ts.isFunctionDeclaration(current)) return current.name?.text;
    if (ts.isVariableDeclaration(current) && ts.isIdentifier(current.name)) return current.name.text;
    current = current.parent;
  }
  return undefined;
};

const unwrappedExpression = (node: ts.Expression): ts.Expression => {
  let current = node;
  while (ts.isAsExpression(current) || ts.isParenthesizedExpression(current)) {
    current = current.expression;
  }
  return current;
};

const calledIdentifierName = (node: ts.CallExpression): string | undefined => {
  if (ts.isIdentifier(node.expression)) return node.expression.text;
  if (ts.isPropertyAccessExpression(node.expression)) return node.expression.name.text;
  return undefined;
};

const isPrimitiveIdentifierType = (
  checker: ts.TypeChecker,
  type: ts.Type,
  policy: Policy,
  seen: Set<ts.Type> = new Set(),
): boolean => {
  if (seen.has(type) || semanticTypeName(type, policy) || localIdentifierTypeName(type)) return false;
  seen.add(type);
  if (type.flags & (ts.TypeFlags.Any | ts.TypeFlags.Unknown | ts.TypeFlags.StringLike | ts.TypeFlags.NumberLike)) {
    return true;
  }
  if (
    type.isUnionOrIntersection() &&
    type.types.some((item) => isPrimitiveIdentifierType(checker, item, policy, seen))
  ) {
    return true;
  }
  const typeArguments = checker.getTypeArguments(type as ts.TypeReference);
  if (typeArguments.some((item) => isPrimitiveIdentifierType(checker, item, policy, seen))) return true;
  return type.getCallSignatures().some((signature) =>
    signature.parameters.some((parameter) => {
      const declaration = parameter.valueDeclaration ?? parameter.declarations?.[0];
      return declaration
        ? isPrimitiveIdentifierType(checker, checker.getTypeOfSymbolAtLocation(parameter, declaration), policy, seen)
        : false;
    }),
  );
};

const checkIdentifier = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.Node,
  identifier: ts.Identifier,
  usedExemptions: Set<number>,
  migratedDomainFile: boolean,
): Issue | undefined => {
  if (!isCandidateName(identifier.text, policy)) return undefined;
  const identifierType = checker.getTypeAtLocation(identifier);
  if (identifierType.getCallSignatures().length > 0) return undefined;
  const required = expectedType(identifier.text, policy);
  const classification = classify(identifier.text, policy);
  const exemption = exemptionFor(sourceFile, node);
  if (classification === "external" || classification === "false_positive") return undefined;
  if (classification === "transport" || classification === "local") {
    if (!isPrimitiveIdentifierType(checker, identifierType, policy)) return undefined;
    if (exemption?.validPosition && validExemptionReason(exemption.reason, policy)) {
      usedExemptions.add(exemption.start);
      return undefined;
    }
    return issueAt(
      sourceFile,
      identifier,
      `SEMTYP001: unknown primitive identifier "${identifier.text}" requires policy or exemption`,
    );
  }
  if (semanticTypeName(identifierType, policy) === required) return undefined;
  if (frontendEnforcementMode(identifier.text, policy) !== "always" && !migratedDomainFile) return undefined;
  return issueAt(
    sourceFile,
    identifier,
    `SEMTYP002: "${identifier.text}" must use ${required}, found ${checker.typeToString(
      checker.getTypeAtLocation(identifier),
    )}`,
  );
};

const checkDeclaration = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.Node,
  usedExemptions: Set<number>,
  migratedDomainFile: boolean,
): Issue[] => {
  if (
    !ts.isVariableDeclaration(node) &&
    !ts.isParameter(node) &&
    !ts.isPropertyDeclaration(node) &&
    !ts.isPropertySignature(node) &&
    !ts.isPropertyAssignment(node)
  ) {
    return [];
  }
  if (ts.isPropertyAssignment(node) && rootExpressionIdentifierName(node.initializer) === "z") return [];
  return bindingNames(node.name)
    .map((identifier) =>
      checkIdentifier(sourceFile, checker, policy, node, identifier, usedExemptions, migratedDomainFile),
    )
    .filter((issue): issue is Issue => issue !== undefined);
};

const checkAssertion = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  policy: Policy,
  node: ts.Node,
  relative: string,
): Issue[] => {
  if (!ts.isAsExpression(node)) return [];
  const asserted = semanticTypeName(checker.getTypeFromTypeNode(node.type), policy);
  if (!asserted) return [];
  const allowedFunction = `trusted${asserted}`;
  return relative === CONVERSION_MODULE && enclosingFunctionName(node) === allowedFunction
    ? []
    : [issueAt(sourceFile, node, `SEMTYP003: ${asserted} assertion is only allowed in ${allowedFunction}`)];
};

const checkByteSizeConversion = (
  sourceFile: ts.SourceFile,
  node: ts.Node,
  relative: string,
  policy: Policy,
): Issue[] => {
  if (relative === BYTE_SIZE_FORMATTER_FILE || !ts.isBinaryExpression(node)) return [];
  if (node.operatorToken.kind !== ts.SyntaxKind.AsteriskToken && node.operatorToken.kind !== ts.SyntaxKind.SlashToken) {
    return [];
  }
  const operands = [node.left, node.right];
  const hasByteSizeOperand = operands.some(
    (operand) => ts.isIdentifier(operand) && isByteSizeName(operand.text, policy),
  );
  const hasConversionLiteral = operands.some(
    (operand) => ts.isNumericLiteral(operand) && BYTE_SIZE_CONVERSION_FACTORS.has(Number(operand.text)),
  );
  if (!hasByteSizeOperand || !hasConversionLiteral) return [];
  return [
    issueAt(
      sourceFile,
      node,
      "SEMTYP006: ByteSize values must convert to human-readable units via formatBytes(), not raw 1024/1000 arithmetic",
    ),
  ];
};

const checkSessionIdLiteralConversion = (sourceFile: ts.SourceFile, node: ts.Node): Issue[] => {
  if (!ts.isCallExpression(node) || !SESSION_ID_CONVERTERS.has(calledIdentifierName(node) ?? "")) return [];
  const firstArgument = node.arguments[0];
  if (!firstArgument) return [];
  const unwrapped = unwrappedExpression(firstArgument);
  if (!ts.isStringLiteral(unwrapped) && !ts.isNoSubstitutionTemplateLiteral(unwrapped)) return [];
  if (UUID_PATTERN.test(unwrapped.text)) return [];
  return [
    issueAt(
      sourceFile,
      unwrapped,
      `SEMTYP008: ${calledIdentifierName(node)}() must not brand non-UUID SessionId literal "${unwrapped.text}"`,
    ),
  ];
};

const checkBlockingUsage = (
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  program: ts.Program,
  policy: Policy,
  rootDir: string,
  ccw: CcwDecisionContext | undefined,
): Issue[] => {
  const relative = normalize(path.relative(rootDir, sourceFile.fileName));
  const issues: Issue[] = [];
  const usedExemptions = new Set<number>();
  const declarations = new Set<ts.Node>();

  const visit = (node: ts.Node): void => {
    if (
      ts.isVariableDeclaration(node) ||
      ts.isParameter(node) ||
      ts.isPropertyDeclaration(node) ||
      ts.isPropertySignature(node) ||
      ts.isPropertyAssignment(node)
    ) {
      declarations.add(node);
      if (relative !== CONVERSION_MODULE) {
        issues.push(
          ...checkDeclaration(sourceFile, checker, policy, node, usedExemptions, isMigratedDomainFile(relative)),
        );
      }
    }
    issues.push(...checkAssertion(sourceFile, checker, policy, node, relative));
    issues.push(...checkByteSizeConversion(sourceFile, node, relative, policy));
    issues.push(...checkSessionIdLiteralConversion(sourceFile, node));
    issues.push(...checkReverseBrandCast(sourceFile, checker, policy, node, relative, rootDir));
    issues.push(...checkTrustedConstructorBypass(sourceFile, checker, node, relative, rootDir));
    issues.push(...checkChatBoundarySemanticBypass(sourceFile, checker, policy, node));
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  issues.push(...checkCcwUsage(sourceFile, checker, program, ccw));

  for (const directive of exemptionDirectives(sourceFile, "primitive-type-exempt")) {
    if (usedExemptions.has(directive.start)) continue;
    const node = [...declarations].find((candidate) => exemptionFor(sourceFile, candidate)?.start === directive.start);
    const detail = !validExemptionReason(directive.reason, policy)
      ? "reason is missing, too short, or contains a placeholder term"
      : node
        ? "exemption is unused or misplaced"
        : "exemption has no declaration";
    issues.push(issueAtPosition(sourceFile, directive.start, `SEMTYP004: ${detail}`));
  }
  return issues;
};

const analyzeFrontend = (rootDir: string): Issue[] => {
  const configPath = ts.findConfigFile(rootDir, ts.sys.fileExists, "tsconfig.json");
  if (!configPath) throw new Error("tsconfig.json was not found");
  const config = ts.readConfigFile(configPath, ts.sys.readFile);
  const parsed = ts.parseJsonConfigFileContent(config.config, ts.sys, rootDir);
  const program = createFrontendAnalysisProgram(parsed.fileNames, parsed.options);
  const checker = program.getTypeChecker();
  let policy: Policy;
  try {
    policy = loadSemanticTypesPolicy(rootDir);
  } catch (error) {
    return [
      {
        file: POLICY_PATH,
        line: 1,
        column: 1,
        message: `SEMTYP005: semantic policy validation failed: ${error instanceof Error ? error.message : String(error)}`,
      },
    ];
  }
  const ccw = ccwContextForProgram(rootDir, program, checker);
  const blockingIssues: Issue[] = [];

  for (const sourceFile of program.getSourceFiles()) {
    if (!shouldScan(sourceFile.fileName, rootDir)) continue;
    blockingIssues.push(...checkBlockingUsage(sourceFile, checker, program, policy, rootDir, ccw));
  }
  for (const sourceFile of program.getSourceFiles()) {
    if (!isChatSemanticBuilderTestSource(sourceFile.fileName, rootDir)) continue;
    blockingIssues.push(...checkSemanticBuilderFieldCompatibility(sourceFile, checker, rootDir));
  }
  if (policy.frontend_exemption_budget) {
    blockingIssues.push(
      ...checkFrontendExemptionBudget(
        policy,
        collectFrontendExemptionInventoryFromProgram(rootDir, program, checker, policy),
      ),
    );
  }
  return blockingIssues;
};

export const checkFrontendUsage = (rootDir: string = process.cwd()): Issue[] => analyzeFrontend(rootDir);
export const runCheck = checkFrontendUsage;

if (isCli(import.meta.url)) void runCli(runCheck, "Semantic identifier usage is valid.");
